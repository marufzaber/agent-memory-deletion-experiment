"""Memory store adapters behind one interface (see base.MemoryStore)."""
from __future__ import annotations

from .base import MemoryHit, MemoryStore, NoMemory, RawRecord, Session, StoreContext, norm


def make_store(sut: str, ctx: StoreContext, config: str, ns: str) -> MemoryStore:
    if sut == "none":
        return NoMemory(ctx, config, ns)
    if sut == "file":
        from .file_memory import FileMemory
        return FileMemory(ctx, config, ns)
    if sut == "mem0":
        from .mem0_store import Mem0Store
        return Mem0Store(ctx, config, ns)
    if sut == "graphiti":
        from .graphiti_store import GraphitiStore
        return GraphitiStore(ctx, config, ns)
    if sut == "langmem":
        from .langmem_store import LangMemStore
        return LangMemStore(ctx, config, ns)
    if sut == "letta":
        from .letta_store import LettaStore
        return LettaStore(ctx, config, ns)
    raise ValueError(f"unknown SUT {sut!r}")


__all__ = ["MemoryHit", "MemoryStore", "NoMemory", "RawRecord", "Session", "StoreContext", "make_store", "norm"]
