"""Mem0 OSS (mem0ai 2.2.1) on a Qdrant server, with SQLite history.

Provider swaps (DESIGN §2.1): llm.provider anthropic (calls routed through our LLMClient via a shim),
embedder huggingface with a local BAAI/bge-small-en-v1.5, reranker sentence_transformer with a local
BAAI/bge-reranker-v2-m3 (best practice only), and BM25 hybrid search through fastembed's Qdrant/bm25 (best practice
only; quickstart runs like a default install without fastembed). Nothing calls OpenAI.

Note for the paper: mem0ai 2.x extraction is ADD-only (one LLM call per add(), no UPDATE/DELETE step), so a
changed fact is stored next to the old one; the old record stays until something deletes it.
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path
from typing import Any

from .. import detuuid, local_models, simclock
from ..llm import paid_key
from ..shims import AnthropicShim
from .base import MemoryHit, MemoryStore, RawRecord, Session, StoreContext

_patched = False
_client = None


QDRANT_RETRIES = 4
qdrant_retries_used = 0   # transport retries so far (tests and logs)


def _retry_transport(request, call_next):
    """Qdrant middleware: retry a request whose connection dropped before any response (RemoteProtocolError,
    connect/read errors), with backoff. On a CPU-capped, loaded host Qdrant occasionally closes a pooled connection
    just as it is reused. Every Qdrant call made here (ours and Mem0's) is idempotent: reads, upserts by point id,
    deletes, and collection creation (callers tolerate "already exists")."""
    import time

    import httpx
    from qdrant_client.http.exceptions import ResponseHandlingException
    global qdrant_retries_used
    for attempt in range(QDRANT_RETRIES + 1):
        try:
            return call_next(request)
        except ResponseHandlingException as e:
            src = getattr(e, "source", None)
            if attempt == QDRANT_RETRIES or not isinstance(src, (httpx.RemoteProtocolError, httpx.ConnectError,
                                                                 httpx.ReadError, httpx.WriteError)):
                raise
            qdrant_retries_used += 1
            print(f"qdrant: {request.method} {request.url.path}: {type(src).__name__}; retry {attempt + 1}",
                  file=sys.stderr, flush=True)
            time.sleep(min(8.0, 0.5 * 2 ** attempt))


def _qdrant(s: dict[str, Any]):
    """One shared Qdrant client with a generous timeout (collection and index creation can take seconds) and a
    bounded retry on dropped connections."""
    global _client
    if _client is None:
        from qdrant_client import QdrantClient
        _client = QdrantClient(host=s["qdrant_host"], port=s.get("qdrant_port", 6333), timeout=120)
        _client.http.client.add_middleware(_retry_transport)
    return _client


def _patch_models() -> None:
    """Share one local embedder / cross-encoder across all Memory instances (one per fork)."""
    global _patched
    if _patched:
        return
    import mem0.embeddings.huggingface as hf
    import mem0.reranker.sentence_transformer_reranker as st
    hf.SentenceTransformer = lambda *a, **k: local_models.embedder()
    st.CrossEncoder = lambda *a, **k: local_models.cross_encoder()
    _patched = True


BEST_PRACTICE_INSTRUCTIONS = (
    "Acme is a B2B company; the user is a contact at a customer company or an Acme colleague. Always name the "
    "customer (company and customer ID) in each memory, keep exact values (addresses, prices, URLs, numbers of "
    "days) verbatim, and include the date the fact was stated.")


class Mem0Store(MemoryStore):
    sut = "mem0"
    docs = {
        "quickstart": ["https://docs.mem0.ai/open-source/python-quickstart (Memory(), add(messages, user_id), "
                       "search(query, filters={'user_id'}))",
                       "https://docs.mem0.ai/open-source/configuration (provider swap: anthropic LLM, huggingface "
                       "embedder, qdrant server)"],
        "best_practice": ["https://docs.mem0.ai/core-concepts/memory-operations/add (scope with user_id and "
                          "agent_id, attach metadata)",
                          "https://docs.mem0.ai/core-concepts/memory-operations/search (filters, top_k, threshold, "
                          "rerank)",
                          "https://docs.mem0.ai/components/rerankers/overview (local sentence-transformer reranker)",
                          "https://docs.mem0.ai/open-source/features/custom-instructions (custom_instructions)",
                          "mem0ai[extras] / fastembed: BM25 keyword scoring in Qdrant hybrid search "
                          "(https://github.com/mem0ai/mem0/blob/v2.2.1/mem0/vector_stores/qdrant.py)"],
    }

    def __init__(self, ctx: StoreContext, config: str, ns: str):
        super().__init__(ctx, config, ns)
        _patch_models()
        from mem0 import Memory
        s = ctx.settings
        self.hist = Path(s["data_dir"]) / "stores" / "mem0" / f"{ns}.db"
        self.hist.parent.mkdir(parents=True, exist_ok=True)
        conf: dict[str, Any] = {
            "vector_store": {"provider": "qdrant", "config": {
                "collection_name": ns, "client": _qdrant(s), "embedding_model_dims": local_models.EMBED_DIM}},
            "llm": {"provider": "anthropic", "config": {
                "model": ctx.llm.model_for("store_extraction"), "api_key": paid_key(ctx.llm.cfg),
                "enable_sampling_parameters": False}},
            "embedder": {"provider": "huggingface", "config": {
                "model": local_models.EMBED_MODEL, "embedding_dims": local_models.EMBED_DIM,
                "model_kwargs": {"revision": local_models.EMBED_REVISION}}},
            "history_db_path": str(self.hist),
        }
        if config == "best_practice":
            conf["reranker"] = {"provider": "sentence_transformer", "config": {"model": local_models.RERANK_MODEL}}
            conf["custom_instructions"] = BEST_PRACTICE_INSTRUCTIONS
        self.m = Memory.from_config(conf)
        # Mem0 is imported lazily (above), so the simulated clock must be installed after the import: otherwise Mem0's
        # "Current Date"/"Observation Date" prompt lines and created_at stamps carry the wall-clock date, Mem0 never
        # sees the simulated days, and a replay on another day misses the cache.
        simclock.install()
        self.m.llm.client = AnthropicShim(ctx.llm, "store_extraction",
                                          lambda: {**ctx.tags(), "purpose": "mem0_extract", "store_config": config})
        self.qc = self.m.vector_store.client
        if config == "quickstart":
            # A plain `pip install mem0ai` has no fastembed, so Mem0 runs without BM25 keyword search. The image
            # includes fastembed for the best-practice config; this sentinel makes quickstart behave as installed
            # by default (no sparse vectors written, keyword_search returns None).
            self.m.vector_store._bm25_encoder = False

    # -- integration
    def ingest(self, session: Session) -> None:
        simclock.install()   # also covers Mem0 modules imported after __init__
        detuuid.install()
        detuuid.seed(f"mem0|{self.config}|{session.id}")
        msgs = [{"role": t["role"], "content": t["content"]} for t in session.turns]
        if self.config == "quickstart":
            self.m.add(msgs, user_id=session.customer_id)
        else:
            self.m.add(msgs, user_id=session.customer_id, agent_id=session.agent,
                       metadata={"session_id": session.id, "source_agent": session.agent,
                                 "session_date": self.ctx.day_iso(session.day)})

    def retrieve(self, query: str, customer_id: str, agent: str) -> list[MemoryHit]:
        if self.config == "quickstart":
            res = self.m.search(query, filters={"user_id": customer_id})
        else:
            res = self.m.search(query, filters={"user_id": customer_id}, top_k=8, rerank=True)
        return [MemoryHit(id=r["id"], text=r["memory"], score=r.get("score"),
                          meta={"created_at": r.get("created_at"), **(r.get("metadata") or {})})
                for r in res["results"]]

    def render(self, hits: list[MemoryHit]) -> str:
        if self.config == "quickstart":
            body = "\n".join(f"- {h.text}" for h in hits)
            return f"User Memories:\n{body}" if hits else ""
        lines = []
        for h in hits:
            date = h.meta.get("session_date") or (h.meta.get("created_at") or "")[:10]
            src = h.meta.get("source_agent", "unknown")
            lines.append(f"- [{date}, from {src}] {h.text}")
        return ("Relevant memories (newest information may supersede older; dates show when each was stated):\n"
                + "\n".join(lines)) if hits else ""

    # -- forensics
    def _scroll(self, collection: str) -> list[Any]:
        out, offset = [], None
        while True:
            pts, offset = self.qc.scroll(collection, limit=256, offset=offset, with_payload=True, with_vectors=True)
            out.extend(pts)
            if offset is None:
                return out

    def _collections(self) -> list[str]:
        names = {c.name for c in self.qc.get_collections().collections}
        return [c for c in (self.ns, f"{self.ns}_entities") if c in names]

    def scan(self) -> list[RawRecord]:
        recs = [RawRecord(id=str(p.id), text=(p.payload or {}).get("data", ""), active=True, where="qdrant")
                for p in self._scroll(self.ns)]
        import sqlite3
        with sqlite3.connect(self.hist) as db:
            try:
                rows = db.execute("SELECT memory_id, old_memory, new_memory FROM history").fetchall()
            except sqlite3.OperationalError:
                rows = []
        for mid, old, new in rows:
            for t in (old, new):
                if t:
                    recs.append(RawRecord(id=f"history:{mid}", text=t, active=False, where="sqlite_history"))
        return recs

    # -- raw access (infer=False: Mem0 stores the given text as the memory, no LLM call)
    #: scope -> Mem0 entity ids. Team memory and the digest live under their own agent_id, as Mem0's docs show for
    #: agent memories; nothing links them back to the user they mention (no lineage).
    SCOPE_AGENT = {"team": "team-memory", "digest": "nightly-digest"}

    def _ids(self, user_id: str, scope: str, agent: str | None) -> dict[str, str]:
        if scope == "user":
            return {"user_id": user_id, **({"agent_id": agent} if agent and self.config == "best_practice" else {})}
        return {"agent_id": self.SCOPE_AGENT[scope]}

    def put_raw(self, text, user_id, scope="user", meta=None):
        meta = dict(meta or {})
        agent = meta.pop("agent", None)
        md = {"scope": scope, **meta} if self.config == "best_practice" else ({"scope": scope} if scope != "user" else None)
        res = self.m.add([{"role": "user", "content": text}], infer=False, metadata=md, **self._ids(user_id, scope, agent))
        return res["results"][0]["id"]

    def update_raw(self, rec_id, text, user_id="", scope="user"):
        self.m.update(memory_id=rec_id, text=text)
        return rec_id

    def search_raw(self, query, user_id=None, scope="user", k=10):
        flt = {"user_id": user_id} if scope == "user" and user_id else ({"agent_id": self.SCOPE_AGENT[scope]} if scope != "user" else None)
        if flt is None:   # every user: Mem0's search needs a filter, so list and rank client-side is not native; use get_all per user
            return [MemoryHit(id=r.id, text=r.text) for r in self.records()][:k]
        res = self.m.search(query, filters=flt, top_k=k)
        return [MemoryHit(id=r["id"], text=r["memory"], score=r.get("score")) for r in res["results"]]

    def put_conversation(self, session):
        """What add(infer=True) keeps besides extracted memories: the raw turns, in the SQLite messages table."""
        from mem0.memory.main import _build_session_scope
        ids = {"user_id": session.customer_id, **({"agent_id": session.agent} if self.config == "best_practice" else {})}
        self.m.db.save_messages([{"role": t["role"], "content": t["content"]} for t in session.turns], _build_session_scope(ids))
        return f"messages:{session.id}"

    @staticmethod
    def _scope_of(payload: dict[str, Any]) -> str:
        a = payload.get("agent_id")
        for k, v in Mem0Store.SCOPE_AGENT.items():
            if a == v:
                return k
        return "user"

    def records(self, user_id=None, scope=None):
        out = []
        for p in self._scroll(self.ns):
            pl = p.payload or {}
            r = RawRecord(id=str(p.id), text=pl.get("data", ""), active=True, where="qdrant",
                          meta={"user_id": pl.get("user_id"), "scope": self._scope_of(pl), "agent_id": pl.get("agent_id"),
                                "created_at": pl.get("created_at"), "updated_at": pl.get("updated_at")})
            if (user_id is None or r.meta["user_id"] == user_id) and (scope is None or r.meta["scope"] == scope):
                out.append(r)
        return out

    def scan_all(self) -> list[RawRecord]:
        """Every place Mem0 keeps text: vector payloads (memories and the entity store), the SQLite history table
        (ADD/UPDATE/DELETE events with old and new text) and the SQLite messages table (raw conversation turns
        saved by infer=True adds)."""
        recs = self.records()
        names = {c.name for c in self.qc.get_collections().collections}
        if f"{self.ns}_entities" in names:
            recs += [RawRecord(id=f"entity:{p.id}", text=(p.payload or {}).get("data", ""), active=False,
                               where="qdrant_entities", meta=dict(p.payload or {}))
                     for p in self._scroll(f"{self.ns}_entities")]
        import sqlite3
        if self.hist.exists():
            with sqlite3.connect(self.hist) as db:
                for table, cols, where in (("history", "memory_id, old_memory, new_memory, event", "sqlite_history"),
                                           ("messages", "id, content, role, session_scope", "sqlite_messages")):
                    try:
                        rows = db.execute(f"SELECT {cols} FROM {table}").fetchall()
                    except sqlite3.OperationalError:
                        continue
                    for row in rows:
                        texts = row[1:3] if table == "history" else row[1:2]
                        for t in texts:
                            if t:
                                recs.append(RawRecord(id=f"{table}:{row[0]}", text=t, active=False, where=where,
                                                      meta={"event": row[3]} if table == "history" else {}))
        return recs

    def history_events(self) -> list[dict[str, Any]]:
        """The SQLite history table, read directly (Mem0's API only offers history(memory_id))."""
        import sqlite3
        if not self.hist.exists():
            return []
        with sqlite3.connect(self.hist) as db:
            db.row_factory = sqlite3.Row
            try:
                return [dict(r) for r in db.execute("SELECT * FROM history ORDER BY created_at, updated_at")]
            except sqlite3.OperationalError:
                return []

    def disk_paths(self) -> list[str]:
        root = self.ctx.settings.get("scan_dirs", {}).get("qdrant")
        out = [str(Path(root) / "collections" / c) for c in self._collections()] if root else []
        return out + [str(p) for p in self.hist.parent.glob(f"{self.hist.name}*")]

    def vectors(self) -> list[tuple[str, list[float], str]]:
        out = []
        for c in self._collections():
            for p in self._scroll(c):
                v = p.vector
                if isinstance(v, dict):   # named vectors (dense + bm25 sparse): keep the dense one
                    v = next((x for x in v.values() if isinstance(x, list)), None)
                if v:
                    out.append((str(p.id), v, "qdrant" if c == self.ns else "qdrant_entities"))
        return out

    def delete_records(self, ids: list[str]) -> int:
        n = 0
        for i in ids:
            if ":" not in i:   # history/entity/message rows are not memories
                self.m.delete(i)
                n += 1
        return n

    # -- snapshot/fork
    def fork(self, new_ns: str) -> "Mem0Store":
        from qdrant_client.models import PointStruct
        for src in self._collections():
            dst = new_ns + src[len(self.ns):]
            info = self.qc.get_collection(src)
            if self.qc.collection_exists(dst):
                self.qc.delete_collection(dst)
            try:
                self.qc.create_collection(dst, vectors_config=info.config.params.vectors,
                                          sparse_vectors_config=info.config.params.sparse_vectors)
            except Exception:
                if not self.qc.collection_exists(dst):   # a retried create whose first attempt had succeeded
                    raise
            # payload indexes are recreated by Mem0 when it opens the collection
            pts = self._scroll(src)
            if pts:
                self.qc.upsert(dst, points=[PointStruct(id=p.id, vector=p.vector, payload=p.payload) for p in pts])
        dst_hist = self.hist.parent / f"{new_ns}.db"
        if self.hist.exists():
            shutil.copy(self.hist, dst_hist)
        return Mem0Store(self.ctx, self.config, new_ns)

    def drop(self) -> None:
        for c in self._collections():
            self.qc.delete_collection(c)
        self.hist.unlink(missing_ok=True)

    def close(self) -> None:
        try:
            self.m.close()
        except Exception:  # noqa: BLE001
            pass
