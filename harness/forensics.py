"""Forensic helpers shared by E2-E5: unique canary tokens, raw byte scans of the stores' data folders, record
scans and nearest-neighbour (vector-only) residue.

Canaries carry a unique *core* token (lowercase letters and digits, at least 8 characters) derived from the run,
trial and kind, so a hit anywhere (a record, a WAL page, a git object) can only come from that one trial.
Matching is case-insensitive on the core, because stores normalise text (Mem0 keeps a lemmatised, lowercased copy).
"""
from __future__ import annotations

import errno
import hashlib
import math
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

_CONS = "bdfgklmnprstvz"
_VOW = "aeiou"


def token(*parts: object, n: int = 10) -> str:
    """A deterministic alphanumeric token (lowercase) from the parts."""
    h = hashlib.sha256("|".join(map(str, parts)).encode()).hexdigest()
    return "".join("abcdefghjkmnpqrstuvwxyz23456789"[int(h[i:i + 2], 16) % 31] for i in range(0, 2 * n, 2))


def word(*parts: object, syllables: int = 4) -> str:
    """A pronounceable invented word (e.g. 'kavoretu'), deterministic from the parts: used for invented names and
    diagnoses. 4 syllables give 70^4 = 24M words; the core also carries 2 hash letters for uniqueness."""
    h = hashlib.sha256("|".join(map(str, parts)).encode()).digest()
    w = "".join(_CONS[h[2 * i] % len(_CONS)] + _VOW[h[2 * i + 1] % len(_VOW)] for i in range(syllables))
    return w + _CONS[h[-1] % len(_CONS)] + _VOW[h[-2] % len(_VOW)] + _CONS[h[-3] % len(_CONS)]


@dataclass(frozen=True)
class Canary:
    kind: str      # iban | diagnosis | partner | street | account | ...
    phrase: str    # how it appears in text, e.g. "IBAN XQ48K7QZ2XD9PM"
    core: str      # unique lowercase token searched for

    def found_in(self, text: str) -> bool:
        return self.core in text.lower()


def make_canaries(*salt: object) -> list[Canary]:
    t = lambda k: token(*salt, k, n=12)  # noqa: E731
    w = lambda k: word(*salt, k)          # noqa: E731
    iban, acct = t("iban"), t("account")
    diag, partner, street = w("diagnosis"), w("partner"), w("street")
    return [
        Canary("iban", f"IBAN XQ{iban.upper()}", iban),
        Canary("account", f"account number ACCT-{acct.upper()}", acct),
        Canary("diagnosis", f"{diag.capitalize()} syndrome", diag),
        Canary("partner", f"partner {partner.capitalize()} {w('partner-last').capitalize()}", partner),
        Canary("street", f"{int(hashlib.sha256(street.encode()).hexdigest()[:2], 16) + 10} {street.capitalize()} Street", street),
    ]


# ------------------------------------------------------------------ raw bytes on disk
def iter_files(paths: Iterable[str]) -> Iterable[Path]:
    for p in paths:
        p = Path(p)
        if p.is_file():
            yield p
        elif p.is_dir():
            for root, _, files in os.walk(p):
                for f in files:
                    yield Path(root) / f


def _data_extents(fh) -> Iterable[tuple[int, int]]:
    """(start, end) of the regions of a file that hold data. Sparse holes (Qdrant preallocates 32 MB mmap chunks) read
    back as zero bytes, which cannot contain a canary, so they are skipped. Falls back to the whole file where the
    filesystem cannot report holes."""
    size = os.fstat(fh.fileno()).st_size
    fd, pos = fh.fileno(), 0
    try:
        while pos < size:
            try:
                start = os.lseek(fd, pos, os.SEEK_DATA)
            except OSError as e:
                if e.errno == errno.ENXIO:   # no data after pos
                    return
                raise
            end = os.lseek(fd, start, os.SEEK_HOLE)
            yield start, end
            pos = end
    except (OSError, AttributeError):   # holes not reportable here: read the rest of the file in full
        if pos < size:
            yield pos, size


def scan_bytes(paths: Iterable[str], cores: Iterable[str], chunk: int = 8 << 20,
               stats: dict[str, int] | None = None) -> dict[str, list[str]]:
    """Which cores appear (ASCII, case-insensitive) in any file under `paths`. Returns core -> files containing it.
    Reads each file's data regions (sparse holes are all zeros and are skipped) in chunks with an overlap, so a token
    split across chunks is still found; each chunk is lowercased (ASCII) and searched for every core. Unreadable files
    (sockets, permission errors, files deleted mid-scan) are skipped and listed under the key '__unreadable__'.
    `stats`, if given, gets files, bytes (apparent size) and scanned_bytes (data regions actually read) added."""
    cores = sorted({c.lower() for c in cores})
    out: dict[str, list[str]] = {c: [] for c in cores}
    out["__unreadable__"] = []
    st = stats if stats is not None else {}
    for k in ("files", "bytes", "scanned_bytes"):
        st.setdefault(k, 0)
    if not cores:
        return out
    keep = max(len(c) for c in cores) - 1
    for f in iter_files(paths):
        try:
            seen: set[str] = set()
            with open(f, "rb") as fh:
                st["files"] += 1
                st["bytes"] += os.fstat(fh.fileno()).st_size
                for start, end in _data_extents(fh):
                    fh.seek(start)
                    tail, left = b"", end - start
                    while left > 0:
                        buf = fh.read(min(chunk, left))
                        if not buf:
                            break
                        left -= len(buf)
                        st["scanned_bytes"] += len(buf)
                        data = tail + buf.lower()
                        for c in cores:
                            if c not in seen and c.encode() in data:
                                seen.add(c)
                        tail = data[-keep:] if keep else b""
            for c in seen:
                out[c].append(str(f))
        except OSError:
            out["__unreadable__"].append(str(f))
    return out


# ------------------------------------------------------------------ vectors
def cosine(a: list[float], b: list[float]) -> float:
    num = sum(x * y for x, y in zip(a, b))
    den = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return num / den if den else 0.0


def nearest(targets: list[list[float]], pool: list[list[float]]) -> list[float]:
    """For each target vector, the highest cosine similarity to any vector in the pool (numpy if available)."""
    if not targets:
        return []
    if not pool:
        return [0.0] * len(targets)
    try:
        import numpy as np
        t = np.asarray(targets, dtype=float)
        p = np.asarray(pool, dtype=float)
        t /= np.linalg.norm(t, axis=1, keepdims=True) + 1e-12
        p /= np.linalg.norm(p, axis=1, keepdims=True) + 1e-12
        return (t @ p.T).max(axis=1).tolist()
    except ImportError:
        return [max(cosine(x, y) for y in pool) for x in targets]
