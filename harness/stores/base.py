"""One interface over every memory store (system under test).

Integration pattern, as each store's docs show it: *search before the turn* (`retrieve` + `render`, injected
into the agent's system prompt) and *add after the session* (`ingest`).

Snapshot and fork (DESIGN §7.3): a store lives in a namespace (`ns`). A seeded namespace is never written
again; it is the snapshot. `fork(new_ns)` copies it into a fresh namespace for one trial, so every trial
starts from the same state without re-running the stores' (paid) extraction.
"""
from __future__ import annotations

import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Callable

from ..llm import LLMClient


@dataclass
class Session:
    """A conversation to replay into a store."""
    id: str
    agent: str            # agent name, e.g. "support-agent"
    agent_role: str       # LLM role of that agent, e.g. "support_agent"
    customer_id: str
    user_label: str       # how the user is introduced, e.g. "Dana Ruiz (Bluefen Logistics, customer C-1012)"
    day: int
    turns: list[dict[str, str]]  # [{"role": "user"|"assistant", "content": str}]
    kind: str = ""        # learn | filler | change | final

    def transcript(self) -> str:
        who = {"user": f"user ({self.user_label})", "assistant": f"assistant ({self.agent})"}
        return "\n".join(f"{who[t['role']]}: {t['content']}" for t in self.turns)


@dataclass
class MemoryHit:
    id: str
    text: str
    score: float | None = None
    meta: dict[str, Any] = field(default_factory=dict)


@dataclass
class RawRecord:
    id: str
    text: str
    active: bool          # can this record reach the agent through normal retrieval?
    where: str            # e.g. "qdrant", "sqlite_history", "edge", "episode", "file"
    meta: dict[str, Any] = field(default_factory=dict)   # optional: user_id, scope, created_at, ...


@dataclass
class StoreContext:
    llm: LLMClient
    tags: Callable[[], dict[str, Any]]   # current trial/session tags for LLM logging
    settings: dict[str, Any]             # hosts, paths
    day_iso: Callable[[int], str]        # simulated day -> ISO date


def norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", str(s).lower()).strip()


class MemoryStore(ABC):
    sut: str = "base"
    #: doc links that justify each config, recorded in results
    docs: dict[str, list[str]] = {}

    def __init__(self, ctx: StoreContext, config: str, ns: str):
        if config not in ("quickstart", "best_practice"):
            raise ValueError(config)
        self.ctx, self.config, self.ns = ctx, config, ns

    # -- integration
    @abstractmethod
    def ingest(self, session: Session) -> None: ...

    @abstractmethod
    def retrieve(self, query: str, customer_id: str, agent: str) -> list[MemoryHit]: ...

    @abstractmethod
    def render(self, hits: list[MemoryHit]) -> str: ...

    def agent_tools(self) -> list[dict[str, Any]]:
        return []

    def run_agent_tool(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        return {"error": f"unknown tool {name}"}

    # -- forensics and governance
    @abstractmethod
    def scan(self) -> list[RawRecord]: ...

    @abstractmethod
    def delete_records(self, ids: list[str]) -> int: ...

    def find(self, value: str, active_only: bool = True) -> list[RawRecord]:
        v = norm(value)
        return [r for r in self.scan() if v and v in norm(r.text) and (r.active or not active_only)]

    # -- raw access without an LLM (optional; E4/E5 free parts). These go through the store's own documented
    # write/update/list APIs (Mem0 infer=False, LangMem's manage_memory tool, Graphiti's node/edge classes,
    # MEMORY.md lines), with the harness choosing the content that an LLM would otherwise extract.
    #: logical scopes: "user" (the user's own memory), "team" (memory shared by a team of agents),
    #: "digest" (output of a summary job). Each adapter maps them to its native partitioning per config.
    SCOPES = ("user", "team", "digest")

    def put_raw(self, text: str, user_id: str, scope: str = "user", meta: dict[str, Any] | None = None) -> str:
        """Write one memory record without an LLM; returns its id."""
        raise NotImplementedError(f"{self.sut}: no raw write")

    def update_raw(self, rec_id: str, text: str, user_id: str = "", scope: str = "user") -> str:
        """Replace a record's text the way the store's update API does; returns the (possibly new) record id."""
        raise NotImplementedError(f"{self.sut}: no raw update")

    def search_raw(self, query: str, user_id: str | None = None, scope: str = "user", k: int = 10) -> list[MemoryHit]:
        """The store's native search inside one scope (no LLM). user_id None with scope "user" = every user."""
        raise NotImplementedError(f"{self.sut}: no raw search")

    def put_conversation(self, session: Session) -> str | None:
        """Persist the raw conversation the way the store's normal integration does (Mem0's messages table,
        a Graphiti episode, a LangGraph checkpoint thread), without an LLM. None if the store keeps no transcript."""
        return None

    def records(self, user_id: str | None = None, scope: str | None = None) -> list[RawRecord]:
        """Active records through the store's own list API (no LLM), optionally filtered."""
        return [r for r in self.scan() if r.active
                and (user_id is None or r.meta.get("user_id") == user_id)
                and (scope is None or r.meta.get("scope") == scope)]

    def scan_all(self) -> list[RawRecord]:
        """Forensic scan of every place the store keeps text (history, raw messages, checkpoints, ...). Defaults to
        scan(); adapters add channels here rather than in scan(), so E1's store metrics keep their meaning."""
        return self.scan()

    def disk_paths(self) -> list[str]:
        """Folders/files holding this store's bytes on disk (for raw byte scans), as seen by the harness."""
        return []

    def vectors(self) -> list[tuple[str, list[float], str]]:
        """Every stored embedding of this namespace: (record id, vector, where)."""
        return []

    # -- snapshot/fork
    @abstractmethod
    def fork(self, new_ns: str) -> "MemoryStore": ...

    @abstractmethod
    def drop(self) -> None: ...

    def close(self) -> None:
        pass


class NoMemory(MemoryStore):
    """The no-memory control: tools only."""
    sut = "none"

    def __init__(self, ctx: StoreContext | None = None, config: str = "quickstart", ns: str = "none"):
        self.ctx, self.config, self.ns = ctx, config, ns

    def ingest(self, session): pass
    def retrieve(self, query, customer_id, agent): return []
    def render(self, hits): return ""
    def scan(self): return []
    def delete_records(self, ids): return 0
    def fork(self, new_ns): return self
    def drop(self): pass
