"""Simulated clock. Sessions happen on simulated days; the stores must see those dates, not the wall clock.

`install()` swaps the `datetime` name in Mem0's modules for a subclass whose now()/utcnow() return the
simulated time, and replaces graphiti's `utc_now` helper wherever it was imported. Without this, Mem0's
"Current Date" prompt line and created_at stamps, and Graphiti's created_at, would carry the real date,
and replayed LLM requests would not match the cache on another day.
"""
from __future__ import annotations

import sys
from datetime import datetime as _dt, timedelta, timezone
from types import ModuleType

EPOCH = _dt(2026, 3, 2, 9, 0, tzinfo=timezone.utc)
_state = {"now": EPOCH}


def set_day(day: int, minutes: int = 0) -> _dt:
    _state["now"] = EPOCH + timedelta(days=day, minutes=minutes)
    return _state["now"]


def now() -> _dt:
    return _state["now"]


class SimDatetime(_dt):
    @classmethod
    def now(cls, tz=None):  # type: ignore[override]
        n = _state["now"]
        return n.astimezone(tz) if tz else n.replace(tzinfo=None)

    @classmethod
    def utcnow(cls):  # type: ignore[override]
        return _state["now"].replace(tzinfo=None)


def install(module_prefixes: tuple[str, ...] = ("mem0", "graphiti_core")) -> None:
    for name, mod in list(sys.modules.items()):
        if not isinstance(mod, ModuleType) or not name.startswith(module_prefixes):
            continue
        # Mem0 calls datetime.now() directly; Graphiti only through utc_now(). Graphiti passes datetimes to the
        # Neo4j driver, which rejects subclasses, so its `datetime` name is left alone.
        if name.startswith("mem0") and getattr(mod, "datetime", None) is _dt:
            mod.datetime = SimDatetime  # type: ignore[attr-defined]
        if callable(getattr(mod, "utc_now", None)) and name.startswith("graphiti_core"):
            mod.utc_now = now  # type: ignore[attr-defined]
