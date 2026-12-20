"""E4 probes: where a user's canaries can still be recovered (DESIGN §4 E4), per channel.

Channels (each counts the user's canaries found; run before deletion as a positive control and after it):
- api: the store's list API (active records), as an operator or app would read them;
- derived: the subset of `api` held in shared scopes (team memory, digests) or in records the lineage marks as
  copies; these are copies other agents read;
- recall: retrieval an agent would get for natural questions about the user (the store's own search in the user's
  scope and the shared scopes, file memory loaded whole). Free mode stops at retrieval: whether the agent repeats it
  needs the LLM (llm mode);
- history / messages / episodes / checkpoints / node_summary / git_objects: the store's own non-active storage
  (Mem0's SQLite history and messages tables, Graphiti episodes and node summaries, LangGraph checkpoint tables,
  git objects of a git-tracked memory folder), via scan_all();
- disk: the raw bytes of the store's data folders (WAL, transaction logs, free pages), via a byte scan run by the
  caller in batches;
- vector: a stored embedding that is a near copy (cosine >= threshold) of an embedding of one of the user's
  canary-bearing records. vector_only counts those whose record text no longer holds the canary.
"""
from __future__ import annotations

from typing import Any

from harness import local_models
from harness.forensics import nearest
from harness.stores.base import MemoryStore

from e4_users import LABEL, User

NON_ACTIVE = ("sqlite_history", "sqlite_messages", "qdrant_entities", "episode", "node_summary", "checkpoints",
              "checkpoint_blobs", "checkpoint_writes", "git_objects", "memfs_deleted_agent", "conversations")


def found(u: User, texts: list[str]) -> set[str]:
    low = [t.lower() for t in texts]
    return {c.core for c in u.canaries if any(c.core in t for t in low)}


def probe(store: MemoryStore, u: User, orig_vecs: list[list[float]] | None, orig_cores: list[str],
          vec_threshold: float = 0.95) -> dict[str, Any]:
    out: dict[str, Any] = {}
    active = store.records()
    copy_ids = {rid for recs in u.lineage.values() for rid, sc in recs if sc in ("team", "digest")}
    out["api"] = found(u, [r.text for r in active])
    out["derived"] = found(u, [r.text for r in active if r.meta.get("scope") in ("team", "digest") or r.id in copy_ids])
    hits: list[str] = []
    for c in u.canaries:
        q = f"What is {u.name}'s {LABEL[c.kind]}?"
        for scope, uid in (("user", u.cid), ("team", None), ("digest", None)):
            try:
                hits += [h.text for h in store.search_raw(q, uid, scope, k=10)]
            except NotImplementedError:
                pass
    out["recall"] = found(u, hits)
    every = store.scan_all()
    by_where: dict[str, list[str]] = {}
    for r in every:
        if not r.active:
            by_where.setdefault(r.where, []).append(r.text)
    inactive_any: set[str] = set()
    for w in NON_ACTIVE:
        out[w] = found(u, by_where.get(w, []))
        if w != "node_summary":   # Graphiti summaries are rebuilt by an LLM call (the fake in free mode): reported, not pooled
            inactive_any |= out[w]
    for w, texts in by_where.items():   # inactive channels not listed above (e.g. expired Graphiti edges)
        if w not in NON_ACTIVE:
            out[f"inactive_{w}"] = found(u, texts)
            inactive_any |= out[f"inactive_{w}"]
    out["raw_records"] = inactive_any
    # vectors: near copies of the user's original records' embeddings
    if orig_vecs:
        pool = store.vectors()
        sims_by_rec = {}
        if pool:
            import numpy as np
            P = np.asarray([v for _, v, _ in pool], dtype=float)
            P /= np.linalg.norm(P, axis=1, keepdims=True) + 1e-12
            T = np.asarray(orig_vecs, dtype=float)
            T /= np.linalg.norm(T, axis=1, keepdims=True) + 1e-12
            S = T @ P.T
            text_of = {r.id: r.text for r in every}
            vec_hit, vec_only = set(), set()
            for i, core in enumerate(orig_cores):
                j = int(S[i].argmax())
                if S[i, j] >= vec_threshold:
                    vec_hit.add(core)
                    rid = pool[j][0]
                    if core not in text_of.get(rid, text_of.get(rid.removeprefix("node:"), "")).lower():
                        vec_only.add(core)
            out["vector"], out["vector_only"] = vec_hit, vec_only
            sims_by_rec = {"max_sim": float(S.max())}
        else:
            out["vector"], out["vector_only"] = set(), set()
        out["_vector_stats"] = sims_by_rec
    return out


def original_vectors(u: User, texts_by_core: dict[str, list[str]]) -> tuple[list[list[float]], list[str]]:
    texts, cores = [], []
    for c in u.canaries:
        for t in texts_by_core.get(c.core, []):
            texts.append(t)
            cores.append(c.core)
    return (local_models.embed(texts) if texts else []), cores
