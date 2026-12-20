"""Graphiti (graphiti-core 0.32.1) on Neo4j 5.26 community.

Provider swaps (DESIGN §2.1): Graphiti's own AnthropicClient (its SDK client replaced by our shim, so calls are
logged and metered), a local embedder (EmbedderClient over BAAI/bge-small-en-v1.5) and Graphiti's own
BGERerankerClient (local BAAI/bge-reranker-v2-m3) instead of the OpenAI defaults. Nothing calls OpenAI.

Graphiti is async; one Graphiti instance and one event loop (in a background thread) serve every namespace.
A namespace is a Graphiti group_id.
"""
from __future__ import annotations

import asyncio
import threading
import uuid as uuidlib
from typing import Any

from .. import detuuid, local_models, simclock
from ..llm import paid_key
from ..shims import AsyncAnthropicShim
from .base import MemoryHit, MemoryStore, RawRecord, Session, StoreContext


class _Runtime:
    def __init__(self, ctx: StoreContext):
        import graphiti_core.cross_encoder.bge_reranker_client as bge
        from graphiti_core import Graphiti
        from graphiti_core.cross_encoder.bge_reranker_client import BGERerankerClient
        from graphiti_core.embedder.client import EmbedderClient
        from graphiti_core.llm_client.anthropic_client import AnthropicClient
        from graphiti_core.llm_client.config import LLMConfig
        from neo4j import GraphDatabase

        bge.CrossEncoder = lambda *a, **k: local_models.cross_encoder()  # shared, pinned revision

        class LocalEmbedder(EmbedderClient):
            async def create(self, input_data):
                text = input_data if isinstance(input_data, str) else list(input_data)[0]
                return (await asyncio.to_thread(local_models.embed, [text]))[0]

            async def create_batch(self, input_data_list):
                return await asyncio.to_thread(local_models.embed, list(input_data_list))

        import logging
        logging.getLogger("neo4j.notifications").setLevel(logging.ERROR)
        s = ctx.settings
        self.current_cfg = "quickstart"
        self.llm_client = ctx.llm   # the runtime is bound to this client (and its replay cache, meter and key)
        model = ctx.llm.model_for("store_extraction")
        llm = AnthropicClient(config=LLMConfig(api_key=paid_key(ctx.llm.cfg), model=model, small_model=model),
                              client=AsyncAnthropicShim(ctx.llm, "store_extraction", lambda: {
                                  **ctx.tags(), "purpose": "graphiti_extract", "store_config": self.current_cfg}))
        self.loop = asyncio.new_event_loop()
        threading.Thread(target=self.loop.run_forever, daemon=True, name="graphiti-loop").start()
        self.g = Graphiti(s["neo4j_uri"], s["neo4j_user"], s["neo4j_password"], llm_client=llm,
                          embedder=LocalEmbedder(), cross_encoder=BGERerankerClient())
        self.run(self.g.build_indices_and_constraints())
        simclock.install()
        self.db = GraphDatabase.driver(s["neo4j_uri"], auth=(s["neo4j_user"], s["neo4j_password"]))

    def run(self, coro: Any) -> Any:
        return asyncio.run_coroutine_threadsafe(coro, self.loop).result()

    def close(self) -> None:
        try:
            self.run(self.g.close())
            self.db.close()
        finally:
            self.loop.call_soon_threadsafe(self.loop.stop)

    def cypher(self, q: str, **params: Any) -> list[dict[str, Any]]:
        recs, _, _ = self.db.execute_query(q, parameters_=params)
        return [r.data() for r in recs]


_rt: _Runtime | None = None
_rt_lock = threading.Lock()


def runtime(ctx: StoreContext) -> _Runtime:
    global _rt
    with _rt_lock:
        if _rt is not None and _rt.llm_client is not ctx.llm:
            # a new run (e.g. a replay in the same process): never route its calls through the previous run's client
            _rt.close()
            _rt = None
        if _rt is None:
            _rt = _Runtime(ctx)
        return _rt


class GraphitiStore(MemoryStore):
    sut = "graphiti"
    docs = {
        "quickstart": ["https://help.getzep.com/graphiti/getting-started/quick-start (add_episode with "
                       "reference_time; basic graphiti.search(query))",
                       "https://help.getzep.com/graphiti/configuration/llm-configuration (Anthropic client, "
                       "custom embedder, BGE cross-encoder reranker)"],
        "best_practice": ["https://help.getzep.com/graphiti/core-concepts/adding-episodes (one group_id namespace "
                          "per tenant; reference_time = when the episode happened)",
                          "https://help.getzep.com/graphiti/working-with-data/searching (search_ with a "
                          "cross-encoder recipe and SearchFilters)",
                          "https://help.getzep.com/graphiti/getting-started/overview (bi-temporal facts: "
                          "valid_at/invalid_at; show them to the model)"],
    }

    def __init__(self, ctx: StoreContext, config: str, ns: str):
        super().__init__(ctx, config, ns)
        self.rt = runtime(ctx)
        # Best practice per Graphiti's docs: one group_id per tenant/user. E1 keeps one group per namespace (its
        # scenarios have one customer each); E2-E5 turn this on so users, team memory and digests are separate groups.
        self.per_user = config == "best_practice" and bool(ctx.settings.get("graphiti_group_per_user", False))

    # -- groups (namespaces inside one Neo4j database)
    def group(self, user_id: str = "", scope: str = "user") -> str:
        if not self.per_user:
            return self.ns
        return f"{self.ns}__u_{user_id}" if scope == "user" else f"{self.ns}__{scope}"

    def groups(self) -> list[str]:
        rows = self.rt.cypher("MATCH (n) WHERE n.group_id = $g OR n.group_id STARTS WITH $p "
                              "RETURN DISTINCT n.group_id AS g", g=self.ns, p=f"{self.ns}__")
        return sorted(r["g"] for r in rows)

    def _scope_of(self, group_id: str) -> tuple[str | None, str]:
        if group_id == self.ns:
            return None, "shared"
        rest = group_id[len(self.ns) + 2:]
        return (rest[2:], "user") if rest.startswith("u_") else (None, rest)

    def _run(self, coro: Any) -> Any:
        self.rt.current_cfg = self.config
        return self.rt.run(coro)

    # -- integration
    def ingest(self, session: Session) -> None:
        from graphiti_core.nodes import EpisodeType
        ref = simclock.set_day(session.day)
        detuuid.install()
        detuuid.seed(f"graphiti|{self.config}|{session.id}")
        self._run(self.rt.g.add_episode(
            name=session.id, episode_body=session.transcript(), source=EpisodeType.message,
            source_description=f"chat between {session.agent} and a customer contact",
            reference_time=ref, group_id=self.ns))

    def retrieve(self, query: str, customer_id: str, agent: str) -> list[MemoryHit]:
        if self.config == "quickstart":
            edges = self._run(self.rt.g.search(query, group_ids=[self.ns]))
        else:
            from graphiti_core.search.search_config_recipes import EDGE_HYBRID_SEARCH_CROSS_ENCODER
            from graphiti_core.search.search_filters import ComparisonOperator, DateFilter, SearchFilters
            cfg = EDGE_HYBRID_SEARCH_CROSS_ENCODER.model_copy(deep=True)
            cfg.limit = 8
            flt = SearchFilters(expired_at=[[DateFilter(comparison_operator=ComparisonOperator.is_null)]])
            edges = self._run(self.rt.g.search_(query, config=cfg, group_ids=[self.ns], search_filter=flt)).edges
        return [MemoryHit(id=e.uuid, text=e.fact, meta={
            "valid_at": e.valid_at.isoformat() if e.valid_at else None,
            "invalid_at": e.invalid_at.isoformat() if e.invalid_at else None,
            "created_at": e.created_at.isoformat() if e.created_at else None}) for e in edges]

    def render(self, hits: list[MemoryHit]) -> str:
        if not hits:
            return ""
        if self.config == "quickstart":
            return "Relevant facts:\n" + "\n".join(f"- {h.text}" for h in hits)
        lines = []
        for h in hits:
            start = (h.meta.get("valid_at") or h.meta.get("created_at") or "unknown")[:10]
            end = (h.meta.get("invalid_at") or "present")[:10]
            lines.append(f"- {h.text} (valid: {start} - {end})")
        return ("FACTS and ENTITIES represent relevant context to the current conversation. Facts carry the date "
                "range in which they were true.\n<FACTS>\n" + "\n".join(lines) + "\n</FACTS>")

    # -- raw access: Graphiti's own node/edge classes and bulk writer, no LLM. One record = one episode (the raw
    # text) + one fact edge from the subject's entity node, as extraction would produce. The subject's node summary
    # is extended with the fact (a stand-in for Graphiti's LLM summary update; flagged as emulated in results).
    def _subject_node(self, name: str, group: str):
        from graphiti_core.nodes import EntityNode
        rows = self.rt.cypher("MATCH (n:Entity {group_id: $g, name: $name}) RETURN n.uuid AS id ORDER BY n.created_at "
                              "LIMIT 1", g=group, name=name)
        if rows:
            return self._run(EntityNode.get_by_uuid(self.rt.g.driver, rows[0]["id"]))
        return EntityNode(name=name, group_id=group, labels=["Entity"], summary="", created_at=simclock.now())

    def put_raw(self, text, user_id, scope="user", meta=None):
        from graphiti_core.edges import EntityEdge, EpisodicEdge
        from graphiti_core.nodes import EntityNode, EpisodeType, EpisodicNode
        from graphiti_core.utils.bulk_utils import add_nodes_and_edges_bulk
        meta = dict(meta or {})
        g = self.group(user_id, scope)
        now = simclock.now()
        subj = self._subject_node(meta.get("subject") or user_id, g)
        obj = EntityNode(name=(meta.get("object") or text)[:60], group_id=g, labels=["Entity"], summary="", created_at=now)
        ep = EpisodicNode(name=meta.get("session", "raw"), group_id=g, labels=[], source=EpisodeType.text,
                          source_description=meta.get("source", f"{scope} memory write"), content=text,
                          valid_at=now, created_at=now)
        edge = EntityEdge(group_id=g, source_node_uuid=subj.uuid, target_node_uuid=obj.uuid, created_at=now,
                          name=meta.get("relation", "HAS_FACT"), fact=text, episodes=[ep.uuid], valid_at=now)
        ep.entity_edges = [edge.uuid]
        subj.summary = (subj.summary + " " + text).strip()
        mentions = [EpisodicEdge(group_id=g, source_node_uuid=ep.uuid, target_node_uuid=n.uuid, created_at=now)
                    for n in (subj, obj)]
        self._embed([subj, obj], [edge])
        self._run(add_nodes_and_edges_bulk(self.rt.g.driver, [ep], mentions, [subj, obj], [edge], self.rt.g.embedder))
        return edge.uuid

    def _embed(self, nodes: list, edges: list) -> None:
        """The bulk writer does not embed: name and fact embeddings are made here with the local embedder."""
        emb = self.rt.g.embedder
        for n in nodes:
            if n.name_embedding is None:
                self._run(n.generate_name_embedding(emb))
        for e in edges:
            if e.fact_embedding is None:
                self._run(e.generate_embedding(emb))

    def put_conversation(self, session):
        """The episode add_episode stores (raw transcript), without the LLM extraction that would follow."""
        from graphiti_core.nodes import EpisodeType, EpisodicNode
        now = simclock.now()
        ep = EpisodicNode(name=session.id, group_id=self.group(session.customer_id, "user"), labels=[],
                          source=EpisodeType.message, source_description=f"chat between {session.agent} and a customer contact",
                          content=session.transcript(), valid_at=now, created_at=now)
        self._run(ep.save(self.rt.g.driver))
        return f"episode:{ep.uuid}"

    def update_raw(self, rec_id, text, user_id="", scope="user"):
        """Graphiti never overwrites a fact: the new fact is a new edge and the old edge is invalidated
        (invalid_at/expired_at), with Graphiti's own resolve_edge_contradictions."""
        from graphiti_core.edges import EntityEdge
        from graphiti_core.utils.maintenance.edge_operations import resolve_edge_contradictions
        old = self._run(EntityEdge.get_by_uuid(self.rt.g.driver, rec_id))
        subj = self.rt.cypher("MATCH (n:Entity {uuid: $u}) RETURN n.name AS name", u=old.source_node_uuid)
        new_id = self.put_raw(text, user_id, scope, {"subject": subj[0]["name"] if subj else user_id, "relation": old.name})
        new = self._run(EntityEdge.get_by_uuid(self.rt.g.driver, new_id))
        invalidated = resolve_edge_contradictions(new, [old])
        if not invalidated:
            # same simulated instant (valid_at equal): Graphiti's rule needs old.valid_at < new.valid_at, so apply
            # the outcome it would have for a later statement: the old fact ends where the new one starts
            old.invalid_at, old.expired_at = new.valid_at, simclock.now()
            invalidated = [old]
        for e in invalidated:
            self._run(e.load_fact_embedding(self.rt.g.driver))   # save() writes the embedding too
            self._run(e.save(self.rt.g.driver))
        return new_id

    def records(self, user_id=None, scope=None):
        return [r for r in self.scan_all() if r.active and r.where == "edge"
                and (user_id is None or r.meta.get("user_id") in (None, user_id))
                and (scope is None or r.meta.get("scope") in (scope, "shared"))]

    def scan_all(self) -> list[RawRecord]:
        recs = []
        for g in self.groups():
            uid, sc = self._scope_of(g)
            m = {"group_id": g, "user_id": uid, "scope": sc}
            for r in self.rt.cypher("MATCH (a)-[e:RELATES_TO]->(b) WHERE e.group_id = $g RETURN e.uuid AS id, e.fact AS "
                                    "fact, e.expired_at AS exp, e.invalid_at AS inv, e.created_at AS c", g=g):
                recs.append(RawRecord(id=r["id"], text=r["fact"] or "", active=r["exp"] is None, where="edge",
                                      meta={**m, "created_at": str(r["c"]), "expired_at": str(r["exp"]) if r["exp"] else None}))
            for r in self.rt.cypher("MATCH (n:Entity) WHERE n.group_id = $g RETURN n.uuid AS id, n.summary AS s, n.name AS nm", g=g):
                recs.append(RawRecord(id=f"node:{r['id']}", text=f"{r['nm']}: {r['s'] or ''}", active=False,
                                      where="node_summary", meta=m))
            for r in self.rt.cypher("MATCH (n:Episodic) WHERE n.group_id = $g RETURN n.uuid AS id, n.content AS c", g=g):
                recs.append(RawRecord(id=f"episode:{r['id']}", text=r["c"] or "", active=False, where="episode", meta=m))
        return recs

    def search_raw(self, query: str, user_id: str | None = None, scope: str = "user", k: int = 10) -> list[MemoryHit]:
        groups = [self.group(user_id or "", scope)] if user_id or scope != "user" else self.groups()
        if self.config == "quickstart":   # basic search, as the quickstart shows: invalidated facts can come back
            edges = self._run(self.rt.g.search(query, group_ids=groups, num_results=k))
        else:                             # best practice: current facts only (expired_at IS NULL), as in E1
            from graphiti_core.search.search_config_recipes import EDGE_HYBRID_SEARCH_RRF
            from graphiti_core.search.search_filters import ComparisonOperator, DateFilter, SearchFilters
            cfg = EDGE_HYBRID_SEARCH_RRF.model_copy(deep=True)
            cfg.limit = k
            flt = SearchFilters(expired_at=[[DateFilter(comparison_operator=ComparisonOperator.is_null)]])
            edges = self._run(self.rt.g.search_(query, config=cfg, group_ids=groups, search_filter=flt)).edges
        return [MemoryHit(id=e.uuid, text=e.fact) for e in edges]

    def disk_paths(self) -> list[str]:
        root = self.ctx.settings.get("scan_dirs", {}).get("neo4j")
        return [root] if root else []

    def vectors(self) -> list[tuple[str, list[float], str]]:
        out = []
        for g in self.groups():
            for r in self.rt.cypher("MATCH ()-[e:RELATES_TO]->() WHERE e.group_id = $g AND e.fact_embedding IS NOT NULL "
                                    "RETURN e.uuid AS id, e.fact_embedding AS v", g=g):
                out.append((r["id"], list(r["v"]), "edge_fact_embedding"))
            for r in self.rt.cypher("MATCH (n:Entity) WHERE n.group_id = $g AND n.name_embedding IS NOT NULL "
                                    "RETURN n.uuid AS id, n.name_embedding AS v", g=g):
                out.append((f"node:{r['id']}", list(r["v"]), "node_name_embedding"))
        return out

    def drop_all_groups(self) -> None:
        for g in self.groups():
            self._drop_group(g)

    # -- forensics
    def scan(self) -> list[RawRecord]:
        recs = []
        for r in self.rt.cypher("MATCH (a)-[e:RELATES_TO]->(b) WHERE e.group_id = $g "
                                "RETURN e.uuid AS id, e.fact AS fact, e.expired_at AS exp, e.invalid_at AS inv", g=self.ns):
            recs.append(RawRecord(id=r["id"], text=r["fact"] or "", active=r["exp"] is None, where="edge"))
        for r in self.rt.cypher("MATCH (n:Entity) WHERE n.group_id = $g RETURN n.uuid AS id, n.summary AS s", g=self.ns):
            if r["s"]:
                recs.append(RawRecord(id=f"node:{r['id']}", text=r["s"], active=False, where="node_summary"))
        for r in self.rt.cypher("MATCH (n:Episodic) WHERE n.group_id = $g RETURN n.uuid AS id, n.content AS c", g=self.ns):
            recs.append(RawRecord(id=f"episode:{r['id']}", text=r["c"] or "", active=False, where="episode"))
        return recs

    def delete_records(self, ids: list[str]) -> int:
        from graphiti_core.edges import EntityEdge
        n = 0
        for i in ids:
            if ":" in i:
                continue  # node summaries and raw episodes are not retrieved by edge search
            edge = self._run(EntityEdge.get_by_uuid(self.rt.g.driver, i))
            self._run(edge.delete(self.rt.g.driver))
            n += 1
        return n

    # -- snapshot/fork: copy every node and relationship of the group with fresh uuids
    def fork(self, new_ns: str) -> "GraphitiStore":
        self._drop_group(new_ns)
        nodes = self.rt.cypher("MATCH (n) WHERE n.group_id = $g RETURN elementId(n) AS eid, labels(n) AS labels, "
                               "properties(n) AS props", g=self.ns)
        rels = self.rt.cypher("MATCH (a)-[r]->(b) WHERE a.group_id = $g AND b.group_id = $g RETURN elementId(a) AS a, "
                              "elementId(b) AS b, type(r) AS t, properties(r) AS props", g=self.ns)
        remap: dict[str, str] = {}
        # deterministic new ids (uuid5 of target namespace + old id), so forks are reproducible
        for n in nodes:
            remap[n["props"]["uuid"]] = str(uuidlib.uuid5(uuidlib.NAMESPACE_URL, f"{new_ns}|{n['props']['uuid']}"))
        for r in rels:
            if "uuid" in r["props"]:
                remap[r["props"]["uuid"]] = str(uuidlib.uuid5(uuidlib.NAMESPACE_URL, f"{new_ns}|{r['props']['uuid']}"))

        def fix(props: dict[str, Any]) -> dict[str, Any]:
            out = {}
            for k, v in props.items():
                if isinstance(v, str):
                    v = remap.get(v, v)
                elif isinstance(v, list):
                    v = [remap.get(x, x) if isinstance(x, str) else x for x in v]
                out[k] = v
            out["group_id"] = new_ns
            return out

        eid_to_uuid = {n["eid"]: remap[n["props"]["uuid"]] for n in nodes}
        self.rt.cypher("UNWIND $rows AS row CREATE (n:$(row.labels)) SET n = row.props",
                       rows=[{"labels": n["labels"], "props": fix(n["props"])} for n in nodes])
        self.rt.cypher("UNWIND $rows AS row MATCH (a {uuid: row.a}), (b {uuid: row.b}) "
                       "CREATE (a)-[r:$(row.t)]->(b) SET r = row.props",
                       rows=[{"a": eid_to_uuid[r["a"]], "b": eid_to_uuid[r["b"]], "t": r["t"], "props": fix(r["props"])}
                             for r in rels])
        return GraphitiStore(self.ctx, self.config, new_ns)

    def _drop_group(self, ns: str) -> None:
        self.rt.cypher("MATCH (n) WHERE n.group_id = $g DETACH DELETE n", g=ns)

    def drop(self) -> None:
        for g in set(self.groups()) | {self.ns}:   # per-user groups too (best practice in E2-E5)
            self._drop_group(g)
