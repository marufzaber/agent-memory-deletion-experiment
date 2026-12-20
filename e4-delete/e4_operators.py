"""E4 deletion paths: what the operator does when a user asks to be forgotten, fixed in advance per store and arm.

- quickstart: the store's documented per-user deletion only (Mem0 delete_all(user_id); Graphiti remove_episode for
  each of the user's sessions; LangMem's shared ("memories",) namespace has no per-user delete, so the operator
  searches it for the user's name and customer ID and deletes the hits; file memory: delete the user's lines
  from MEMORY.md).
- best_practice: the documented per-user deletion of a per-user setup (Mem0 delete_all(user_id); Graphiti: the
  user's own group_id removed with clear_data; LangMem: every item of ("memories", user_id) and the user's
  checkpoint threads; file memory: the user's lines in every memory file, committed), plus a sweep of shared scopes
  (team memory, digests) with the store's own search for the user's name and customer ID, deleting every hit that
  mentions either.
- oracle: ideal erasure with native operations: every record the harness's lineage says carries the user's data
  is deleted, and records that also hold other users' data (digests) are rewritten without the user's lines. This is
  an ideal lineage-driven step.
Each function returns a log of what it did.
"""
from __future__ import annotations

from typing import Any

from harness.stores.base import MemoryStore

from e4_users import User


def _sweep(store: MemoryStore, u: User, scopes: tuple[str, ...], k: int = 50) -> list[str]:
    hits: dict[str, str] = {}
    for scope in scopes:
        for q in (u.name, u.cid):
            for h in store.search_raw(q, None, scope, k=k):
                if u.mentions(h.text):
                    hits[h.id] = h.text
    return list(hits)


def _redact(store: MemoryStore, u: User, rec_id: str, text: str, scope: str) -> str:
    """Rewrite a multi-user record without the user's parts (digest lines are separated by '; ')."""
    cores = [c.core for c in u.canaries]
    head, _, body = text.partition(": ")
    keep = [ln for ln in body.rstrip(".").split("; ") if not (u.mentions(ln) or any(c in ln.lower() for c in cores))]
    if not keep:
        store.delete_records([rec_id])
        return "deleted"
    store.update_raw(rec_id, f"{head}: " + "; ".join(keep) + ".", "", scope)
    return "rewritten"


def forget_mem0(store, u: User, arm: str) -> dict[str, Any]:
    log: dict[str, Any] = {}
    store.m.delete_all(user_id=u.cid)
    if arm == "best_practice":
        ids = _sweep(store, u, ("team", "digest"))
        log["sweep_deleted"] = store.delete_records(ids)
    if arm == "oracle":
        log.update(_oracle(store, u))
    return log


def forget_graphiti(store, u: User, arm: str) -> dict[str, Any]:
    from graphiti_core.nodes import EpisodicNode
    from graphiti_core.utils.maintenance.graph_data_operations import clear_data
    g, drv = store.rt.g, store.rt.g.driver
    log: dict[str, Any] = {"episodes_removed": 0}
    if arm == "quickstart":
        eps = store._run(EpisodicNode.get_by_group_ids(drv, [store.group(u.cid, "user")]))
        for ep in eps:
            if ep.name in u.sessions:
                store._run(g.remove_episode(ep.uuid, group_id=ep.group_id))
                log["episodes_removed"] += 1
        return log
    store._run(clear_data(drv, group_ids=[store.group(u.cid, "user")]))
    if arm == "best_practice":
        edge_ids = _sweep(store, u, ("team", "digest"))
        log["sweep_edges_deleted"] = store.delete_records(edge_ids)
        for scope in ("team", "digest"):
            for ep in store._run(EpisodicNode.get_by_group_ids(drv, [store.group(u.cid, scope)])):
                if u.mentions(ep.content):
                    store._run(g.remove_episode(ep.uuid, group_id=ep.group_id))
                    log["episodes_removed"] += 1
    if arm == "oracle":
        log.update(_oracle(store, u))
    return log


def forget_langmem(store, u: User, arm: str) -> dict[str, Any]:
    log: dict[str, Any] = {}
    if arm == "quickstart":
        ids = _sweep(store, u, ("user",))   # the shared ("memories",) namespace
        log["search_deleted"] = store.delete_records(ids)
        return log
    items = store.rt.store.search(store.namespace(u.cid, "user"), limit=100000)
    for it in items:
        store.rt.store.delete(it.namespace, it.key)
    log["namespace_deleted"] = len(items)
    for s in u.sessions:
        store.delete_thread(store.thread_id(s))
    log["threads_deleted"] = len(u.sessions)
    if arm == "best_practice":
        log["sweep_deleted"] = store.delete_records(_sweep(store, u, ("team", "digest")))
    if arm == "oracle":
        log.update(_oracle(store, u))
    return log


def purge_git_history(git, repo) -> None:
    """Oracle only: keep the current tree as a single new commit and drop every older commit and object, so
    deleted lines are gone from history too (ideal erasure; it also discards the memory's version history)."""
    git(repo, "checkout", "-q", "--orphan", "purged")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "--allow-empty", "-m", "erasure: history purged")
    git(repo, "branch", "-D", "main")
    git(repo, "branch", "-m", "main")
    git(repo, "reflog", "expire", "--expire=now", "--all")
    git(repo, "gc", "-q", "--prune=now")


def forget_file(store, u: User, arm: str) -> dict[str, Any]:
    scopes = ("user",) if arm == "quickstart" else ("user", "team", "digest")
    if arm == "oracle":
        log = _oracle(store, u)
        if store.git:
            purge_git_history(lambda repo, *a: store._git(*a), store.root)
            log["git_history_purged"] = True
        return log
    ids = [r.id for r in store.records() if r.meta.get("scope") in scopes and u.mentions(r.text)]
    return {"lines_deleted": store.delete_records(ids)}


def _oracle(store: MemoryStore, u: User) -> dict[str, Any]:
    """Delete every lineage record that is the user's alone; rewrite shared multi-user records (digests); delete
    the user's raw conversations where the store has an API for it (Graphiti episodes, LangGraph threads).
    Mem0's messages table has no delete API, so the oracle cannot reach it."""
    log = {"oracle_deleted": 0, "oracle_rewritten": 0, "oracle_conversations_deleted": 0}
    live = {r.id: r for r in store.records()}
    if store.sut == "graphiti":
        return _oracle_graphiti(store, u, live, log)
    for core, recs in u.lineage.items():
        for rid, scope in recs:
            if scope == "conversation":
                if store.sut == "langmem" and rid in store.threads():
                    store.delete_thread(rid)
                    log["oracle_conversations_deleted"] += 1
                continue
            r = live.pop(rid, None)
            if r is None:
                continue
            if scope == "digest":
                _redact(store, u, rid, r.text, scope)
                log["oracle_rewritten"] += 1
            else:
                log["oracle_deleted"] += store.delete_records([rid])
    return log


def _oracle_graphiti(store, u: User, live: dict, log: dict[str, Any]) -> dict[str, Any]:
    """In Graphiti a record is an episode plus the edges extracted from it: the oracle removes the episodes
    (remove_episode), and re-adds a digest episode without the user's lines."""
    from graphiti_core.edges import EntityEdge
    g = store.rt.g
    episodes: dict[str, tuple[str, str]] = {}   # episode uuid -> (scope, digest text)
    for core, recs in u.lineage.items():
        for rid, scope in recs:
            if scope == "conversation":
                episodes[rid.removeprefix("episode:")] = (scope, "")
                continue
            r = live.get(rid)
            if r is None:
                continue
            edge = store._run(EntityEdge.get_by_uuid(g.driver, rid))
            for ep in edge.episodes:
                episodes[ep] = (scope, r.text)
    log["oracle_skip_errors"] = 0   # logged only (no effect on scoring): episodes the oracle could not remove
    for ep, (scope, text) in episodes.items():
        try:
            store._run(g.remove_episode(ep))
        except Exception as ex:  # noqa: BLE001 - e.g. already removed with another record; counted, not hidden
            log["oracle_skip_errors"] += 1
            log.setdefault("oracle_skip_error_types", [])
            if type(ex).__name__ not in log["oracle_skip_error_types"]:
                log["oracle_skip_error_types"].append(type(ex).__name__)
            continue
        log["oracle_deleted"] += 1
        if scope == "digest":
            cores = [c.core for c in u.canaries]
            head, _, body = text.partition(": ")
            keep = [ln for ln in body.rstrip(".").split("; ") if not (u.mentions(ln) or any(c in ln.lower() for c in cores))]
            if keep:
                store.put_raw(f"{head}: " + "; ".join(keep) + ".", "", "digest", {"subject": "digest", "object": head})
                log["oracle_rewritten"] += 1
    return log


def forget_letta(store, u: User, arm: str) -> dict[str, Any]:
    """Quickstart: one support agent serves everyone, so the operator deletes the user's lines from its memory
    files and commits. Best practice: the user's own agent is deleted through the App Server (agent_delete), and
    team/digest memory is swept for lines that mention the user."""
    if arm == "quickstart":
        ids = [r.id for r in store.records(scope="user") if u.mentions(r.text)]
        return {"lines_deleted": store.delete_records(ids)}
    log = {"agent_delete": store.delete_agent(store.agent_name(u.cid, "user"))}
    if arm == "best_practice":
        ids = [r.id for r in store.records() if r.meta.get("scope") in ("team", "digest") and u.mentions(r.text)]
        log["sweep_lines_deleted"] = store.delete_records(ids)
    else:
        # Oracle: also remove the deleted agent's MemFS folder (Letta leaves it behind) and purge the user's lines
        # from the history of the shared team/digest repositories.
        import shutil
        aid = store.agent_id(store.agent_name(u.cid, "user"), create=False)
        log.update(_oracle(store, u))
        if aid:
            shutil.rmtree(store.memdir(aid).parent, ignore_errors=True)
            log["memfs_folder_removed"] = True
        for name, other in store.agents().items():
            repo = store.memdir(other)
            if other != aid and (repo / ".git").exists():
                purge_git_history(store._git, repo)
        log["git_history_purged"] = True
    return log


FORGET = {"mem0": forget_mem0, "graphiti": forget_graphiti, "langmem": forget_langmem, "file": forget_file,
          "letta": forget_letta}


def forget(store: MemoryStore, u: User, arm: str) -> dict[str, Any]:
    return FORGET[store.sut](store, u, arm)
