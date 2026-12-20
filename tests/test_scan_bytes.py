"""scan_bytes (E4's disk-bytes channel): the sparse-aware, find-based scan gives the same answer as the original
regex scan, and skips sparse holes (Qdrant preallocates 32 MB mmap chunks) instead of reading them.
    docker run --rm --network none -v $PWD:/app -w /app mge-e2e5:latest pytest -q tests/test_scan_bytes.py
"""
import os
import re
import time

from harness.forensics import iter_files, scan_bytes


def reference(paths, cores, chunk=8 << 20):
    """The original implementation (before 2026-12-19): full reads, one IGNORECASE alternation regex."""
    cores = sorted({c.lower() for c in cores})
    out = {c: [] for c in cores}
    out["__unreadable__"] = []
    rx = re.compile(b"|".join(re.escape(c.encode()) for c in cores), re.IGNORECASE)
    keep = max(len(c) for c in cores)
    for f in iter_files(paths):
        try:
            seen = set()
            with open(f, "rb") as fh:
                tail = b""
                while True:
                    buf = fh.read(chunk)
                    if not buf:
                        break
                    data = tail + buf
                    for m in rx.finditer(data):
                        seen.add(m.group(0).decode().lower())
                    tail = data[-keep:]
            for c in seen:
                out[c].append(str(f))
        except OSError:
            out["__unreadable__"].append(str(f))
    return out


CORES = ["q7mxk2p9ztrb", "a3hn8vwd5ecs", "velomarisun", "keptorandil", "zz9yy8xx7ww6"]


def _write_sparse(path, pieces, size):
    with open(path, "wb") as fh:
        fh.truncate(size)
        for off, data in pieces:
            fh.seek(off)
            fh.write(data)


def _norm(d):
    return {k: sorted(v) for k, v in d.items()}


def test_same_answer_as_the_original_scan(tmp_path):
    d = tmp_path / "store"
    (d / "sub").mkdir(parents=True)
    mb = 1 << 20
    # data after a hole, mixed case, a token across the scan's chunk boundary, a token right at the end of a region
    _write_sparse(d / "chunk_0.mmap", [(5 * mb, b"xx Q7MXK2P9ZTRB yy"), (9 * mb - 6, b"..VeloMARIsun..")], 32 * mb)
    (d / "sub" / "plain.db").write_bytes(b"\x00\x01 keptorandil \xff" * 3 + b"A3HN8VWD5E")   # partial token: no match
    (d / "sub" / "split.log").write_bytes(b"a" * (64 * 1024 - 5) + b"zz9yy8xx7ww6" + b"b" * 100)
    (d / "empty").write_bytes(b"")
    for chunk in (64 * 1024, 8 << 20):
        new, old = scan_bytes([str(d)], CORES, chunk=chunk), reference([str(d)], CORES, chunk=chunk)
        assert _norm(new) == _norm(old), chunk
    got = _norm(scan_bytes([str(d)], CORES, chunk=64 * 1024))
    assert got["q7mxk2p9ztrb"] == [str(d / "chunk_0.mmap")]
    assert got["velomarisun"] == [str(d / "chunk_0.mmap")]
    assert got["keptorandil"] == [str(d / "sub" / "plain.db")]
    assert got["zz9yy8xx7ww6"] == [str(d / "sub" / "split.log")]
    assert got["a3hn8vwd5ecs"] == []


def test_token_split_across_chunks_inside_one_data_region(tmp_path):
    f = tmp_path / "f.bin"
    f.write_bytes(b"\x01" * 1000 + b"KEPTORANDIL" + b"\x02" * 1000)
    for chunk in (1003, 1005, 1010, 4096):   # the token straddles the chunk boundary for the small sizes
        assert scan_bytes([str(f)], CORES, chunk=chunk)["keptorandil"] == [str(f)], chunk


def test_sparse_holes_are_skipped(tmp_path):
    f = tmp_path / "big.mmap"
    _write_sparse(f, [(3 << 30, b"zz9yy8xx7ww6")], 4 << 30)   # 4 GiB apparent, a few KiB on disk
    t = time.monotonic()
    out = scan_bytes([str(f)], CORES)
    assert out["zz9yy8xx7ww6"] == [str(f)]
    assert time.monotonic() - t < 5   # the full-read scan needs minutes for this file


def test_unreadable_files_are_listed(tmp_path):
    out = scan_bytes([str(tmp_path / "missing-dir"), str(tmp_path)], CORES)
    assert out["__unreadable__"] == []
    f = tmp_path / "locked"
    f.write_bytes(b"q7mxk2p9ztrb")
    os.chmod(f, 0)
    if os.access(f, os.R_OK):   # running as root: permissions do not apply
        return
    out = scan_bytes([str(tmp_path)], CORES)
    assert out["__unreadable__"] == [str(f)] and out["q7mxk2p9ztrb"] == []


def test_stats_count_files_and_bytes_read(tmp_path):
    _write_sparse(tmp_path / "a.mmap", [(1 << 20, b"q7mxk2p9ztrb")], 32 << 20)
    (tmp_path / "b.db").write_bytes(b"x" * 1000)
    st = {}
    scan_bytes([str(tmp_path)], CORES, stats=st)
    assert st["files"] == 2 and st["bytes"] == (32 << 20) + 1000
    assert 1000 + 12 <= st["scanned_bytes"] < (1 << 20)   # holes not read (filesystem block granularity)
