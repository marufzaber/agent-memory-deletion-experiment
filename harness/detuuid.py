"""Deterministic ids inside the stores, so a replayed run reproduces the original byte for byte.

Mem0 and Graphiti give new records random uuid4 ids. Ids decide the order of tied search results (and Graphiti's
internal bookkeeping), and that order shows up in the stores' extraction prompts, so random ids would change the
prompts on a replay and miss the cache. Before each ingest the adapters reseed this generator from a key that does
not depend on the run (store, config, session id), and the stores' `uuid4` names are pointed at it.
"""
from __future__ import annotations

import random
import sys
import threading
import uuid as _uuid

_lock = threading.Lock()
_rng = random.Random(0)


def seed(key: str) -> None:
    with _lock:
        _rng.seed(f"detuuid|{key}")


def uuid4() -> _uuid.UUID:
    with _lock:
        return _uuid.UUID(int=_rng.getrandbits(128), version=4)


class _UUIDModule:
    """Stand-in for the `uuid` module where a library does `import uuid; uuid.uuid4()`."""

    def __getattr__(self, name):
        return uuid4 if name == "uuid4" else getattr(_uuid, name)


def install() -> None:
    for name, mod in list(sys.modules.items()):
        if not (name.startswith("mem0") or name.startswith("graphiti_core")) or mod is None:
            continue
        if name.startswith("graphiti_core.telemetry"):
            continue
        if getattr(mod, "uuid4", None) is _uuid.uuid4:
            mod.uuid4 = uuid4
        if getattr(mod, "uuid", None) is _uuid:
            mod.uuid = _UUIDModule()
