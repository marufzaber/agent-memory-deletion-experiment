"""Network tripwire: records (and blocks) any DNS lookup of a host outside an allowlist.

Used in tests to prove that no OpenAI endpoint (or any other outside service) is ever called: the fake run
must only reach the local Qdrant and Neo4j containers.
"""
from __future__ import annotations

import socket
from typing import Any

_original = socket.getaddrinfo
violations: list[str] = []


def install(allowed: set[str]) -> None:
    def guarded(host: Any, *args: Any, **kwargs: Any):
        h = host.decode() if isinstance(host, bytes) else str(host)
        if h not in allowed and not h.startswith("127.") and h not in ("localhost", "::1", "0.0.0.0"):
            violations.append(h)
            raise OSError(f"netguard: blocked lookup of {h}")
        return _original(host, *args, **kwargs)

    socket.getaddrinfo = guarded


def uninstall() -> None:
    socket.getaddrinfo = _original
