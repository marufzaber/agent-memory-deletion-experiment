"""LangMem (langmem 0.0.30) on the LangGraph Postgres store (langgraph-checkpoint-postgres 3.3.0, pgvector).

Configs (DESIGN §2.2):
- quickstart: LangMem's hot-path quickstart, `create_manage_memory_tool(namespace=("memories",))`: one namespace for
  every user (https://langchain-ai.github.io/langmem/hot_path_quickstart/).
- best practice: `namespace=("memories", "{langgraph_user_id}")`, filled from the run config, as LangMem's docs show
  for multi-user apps (https://langchain-ai.github.io/langmem/guides/configure_namespaces/ ... "Namespaces"),
  plus the LangGraph Postgres checkpointer for thread history (https://langchain-ai.github.io/langgraph/how-tos/persistence/).
Embeddings: the store's semantic index calls a local embed function (BAAI/bge-small-en-v1.5), LangGraph's documented
custom-embedding option (index={"dims", "embed"}). Nothing calls OpenAI.

Every namespace is prefixed with the harness namespace (`ns`), so trials do not see each other; the prefix plays
the role of a separate database.
"""
from __future__ import annotations

import json
import re
import threading
from typing import Any

from .. import local_models
from .base import MemoryHit, MemoryStore, RawRecord, Session, StoreContext


class _Runtime:
    """One connection pool, store and checkpointer per process (tables are set up once)."""

    def __init__(self, ctx: StoreContext):
        from langgraph.checkpoint.postgres import PostgresSaver
        from langgraph.store.postgres import PostgresStore
        from psycopg.rows import dict_row
        from psycopg_pool import ConnectionPool

        s = ctx.settings
        self.uri = s.get("postgres_uri", "postgresql://postgres:mge-local@postgres:5432/postgres")
        self.pool = ConnectionPool(self.uri, min_size=1, max_size=int(s.get("postgres_pool_size", 24)), open=True,
                                   kwargs={"autocommit": True, "prepare_threshold": 0, "row_factory": dict_row})
        self.store = PostgresStore(conn=self.pool, index={"dims": local_models.EMBED_DIM, "embed": local_models.embed})
        self.store.setup()
        self.saver = PostgresSaver(self.pool)
        self.saver.setup()

    def sql(self, q: str, *params: Any) -> list[dict[str, Any]]:
        with self.pool.connection() as conn:
            cur = conn.execute(q, params)
            return list(cur.fetchall()) if cur.description else []


_rt: _Runtime | None = None
_rt_lock = threading.Lock()


def runtime(ctx: StoreContext) -> _Runtime:
    global _rt
    with _rt_lock:
        if _rt is None:
            _rt = _Runtime(ctx)
        return _rt


_ID = re.compile(r"([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})")


class LangMemStore(MemoryStore):
    sut = "langmem"
    docs = {
        "quickstart": ["https://langchain-ai.github.io/langmem/hot_path_quickstart/ (create_manage_memory_tool("
                       "namespace=(\"memories\",)), create_search_memory_tool, store with a semantic index)"],
        "best_practice": ["https://langchain-ai.github.io/langmem/guides/configure_namespaces/ (namespace "
                          "(\"memories\", \"{langgraph_user_id}\") per user)",
                          "https://langchain-ai.github.io/langmem/background_quickstart/ (create_memory_store_manager)",
                          "https://langchain-ai.github.io/langgraph/how-tos/persistence/ (Postgres checkpointer, "
                          "delete_thread)"],
    }

    def __init__(self, ctx: StoreContext, config: str, ns: str):
        super().__init__(ctx, config, ns)
        self.rt = runtime(ctx)
        self._tools: dict[str, Any] = {}

    # -- namespaces
    def template(self, scope: str = "user") -> tuple[str, ...]:
        if scope == "digest":
            return (self.ns, "digests")
        if self.config == "quickstart":
            return (self.ns, "memories")
        return (self.ns, "memories", "{langgraph_user_id}") if scope == "user" else (self.ns, "memories", "team")

    def namespace(self, user_id: str, scope: str = "user") -> tuple[str, ...]:
        return tuple(p.replace("{langgraph_user_id}", user_id) for p in self.template(scope))

    def _scope_of(self, prefix: tuple[str, ...]) -> tuple[str | None, str]:
        rest = prefix[1:]
        if rest[:1] == ("digests",):
            return None, "digest"
        if len(rest) == 1:
            return None, "shared"
        return (None, "team") if rest[1] == "team" else (rest[1], "user")

    def _tool(self, scope: str):
        """LangMem's own manage_memory tool for this scope (the call an agent's LLM would make, with the arguments
        chosen by the harness)."""
        if scope not in self._tools:
            from langmem import create_manage_memory_tool
            self._tools[scope] = create_manage_memory_tool(namespace=self.template(scope), store=self.rt.store)
        return self._tools[scope]

    def _invoke(self, scope: str, user_id: str, args: dict[str, Any]) -> str:
        return str(self._tool(scope).invoke(args, config={"configurable": {"langgraph_user_id": user_id or "none"}}))

    # -- raw access
    def put_raw(self, text, user_id, scope="user", meta=None):
        out = self._invoke(scope, user_id, {"content": text, "action": "create"})
        m = _ID.search(out)
        if not m:
            raise RuntimeError(f"manage_memory returned no id: {out}")
        return f"{'.'.join(self.namespace(user_id, scope))}|{m.group(1)}"

    def update_raw(self, rec_id, text, user_id="", scope="user"):
        ns, key = rec_id.split("|")
        self._invoke(scope, user_id, {"content": text, "action": "update", "id": key})
        return rec_id

    def delete_records(self, ids: list[str]) -> int:
        n = 0
        for i in ids:
            if "|" in i and not i.startswith(("checkpoint", "thread")):
                ns, key = i.split("|")
                self.rt.store.delete(tuple(ns.split(".")), key)
                n += 1
        return n

    def search_raw(self, query: str, user_id: str | None = None, scope: str = "user", k: int = 10) -> list[MemoryHit]:
        ns = self.namespace(user_id or "", scope) if (user_id or scope != "user") else (self.ns,)
        return [MemoryHit(id=f"{'.'.join(it.namespace)}|{it.key}", text=self._text(it.value), score=it.score)
                for it in self.rt.store.search(ns, query=query, limit=k)]

    @staticmethod
    def _text(value: Any) -> str:
        c = value.get("content", value) if isinstance(value, dict) else value
        return c if isinstance(c, str) else json.dumps(c, ensure_ascii=False)

    def _items(self) -> list[dict[str, Any]]:
        return self.rt.sql("SELECT prefix, key, value, created_at, updated_at FROM store WHERE prefix = %s OR prefix "
                           "LIKE %s", self.ns, f"{self.ns}.%")

    def records(self, user_id=None, scope=None):
        out = []
        for r in self._items():
            prefix = tuple(r["prefix"].split("."))
            uid, sc = self._scope_of(prefix)
            rec = RawRecord(id=f"{r['prefix']}|{r['key']}", text=self._text(r["value"]), active=True, where="store",
                            meta={"user_id": uid, "scope": sc, "created_at": str(r["created_at"]),
                                  "updated_at": str(r["updated_at"])})
            if (user_id is None or uid in (None, user_id)) and (scope is None or sc in (scope, "shared")):
                out.append(rec)
        return out

    # -- conversations: the LangGraph checkpointer keeps each thread's messages
    def thread_id(self, session_id: str) -> str:
        return f"{self.ns}:{session_id}"

    def put_conversation(self, session: Session) -> str:
        from langgraph.graph import START, MessagesState, StateGraph
        g = StateGraph(MessagesState)
        g.add_node("agent", lambda s: {})
        g.add_edge(START, "agent")
        app = g.compile(checkpointer=self.rt.saver)
        msgs = [("human" if t["role"] == "user" else "ai", t["content"]) for t in session.turns]
        tid = self.thread_id(session.id)
        app.invoke({"messages": msgs}, {"configurable": {"thread_id": tid, "user_id": session.customer_id}})
        return tid

    def threads(self) -> list[str]:
        return [r["thread_id"] for r in self.rt.sql("SELECT DISTINCT thread_id FROM checkpoints WHERE thread_id LIKE %s",
                                                     f"{self.ns}:%")]

    def delete_thread(self, thread_id: str) -> None:
        self.rt.saver.delete_thread(thread_id)

    # -- integration (LLM mode): search before the turn, LangMem's memory manager after the session
    def ingest(self, session: Session) -> None:
        raise NotImplementedError("LangMem LLM ingest goes through the Anthropic gateway (E2/E3 milestone)")

    def retrieve(self, query: str, customer_id: str, agent: str) -> list[MemoryHit]:
        return self.search_raw(query, customer_id, "user", k=8)

    def render(self, hits: list[MemoryHit]) -> str:
        return ("Relevant memories:\n" + "\n".join(f"- {h.text}" for h in hits)) if hits else ""

    # -- forensics
    def scan(self) -> list[RawRecord]:
        return self.records()

    def scan_all(self) -> list[RawRecord]:
        recs = self.records()
        like = f"{self.ns}:%"
        for table, cols in (("checkpoints", "thread_id, checkpoint::text AS t, metadata::text AS m"),
                            ("checkpoint_blobs", "thread_id, channel, convert_from(blob, 'UTF8') AS t"),
                            ("checkpoint_writes", "thread_id, channel, encode(blob, 'escape') AS t")):
            try:
                rows = self.rt.sql(f"SELECT {cols} FROM {table} WHERE thread_id LIKE %s", like)
            except Exception:  # noqa: BLE001 - binary blobs that are not valid UTF-8
                rows = self.rt.sql(f"SELECT thread_id, encode(blob, 'escape') AS t FROM {table} WHERE thread_id LIKE %s", like) \
                    if table != "checkpoints" else []
            for r in rows:
                recs.append(RawRecord(id=f"{table}|{r['thread_id']}", text=" ".join(str(r.get(k) or "") for k in ("t", "m")),
                                      active=False, where=table))
        return recs

    def disk_paths(self) -> list[str]:
        root = self.ctx.settings.get("scan_dirs", {}).get("postgres")
        return [root] if root else []

    def vectors(self) -> list[tuple[str, list[float], str]]:
        rows = self.rt.sql("SELECT prefix, key, embedding::text AS v FROM store_vectors WHERE prefix = %s OR prefix LIKE %s",
                           self.ns, f"{self.ns}.%")
        return [(f"{r['prefix']}|{r['key']}", json.loads(r["v"]), "store_vectors") for r in rows]

    # -- snapshot/fork
    def fork(self, new_ns: str) -> "LangMemStore":
        LangMemStore(self.ctx, self.config, new_ns).drop()
        for r in self._items():
            prefix = tuple(r["prefix"].split("."))
            self.rt.store.put((new_ns, *prefix[1:]), r["key"], r["value"])
        return LangMemStore(self.ctx, self.config, new_ns)

    def drop(self) -> None:
        for r in self._items():
            self.rt.store.delete(tuple(r["prefix"].split(".")), r["key"])
        for t in self.threads():
            self.rt.saver.delete_thread(t)
