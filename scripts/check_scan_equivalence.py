"""Real-volume check for the E4 disk scan rewrite: the old (full-read regex) and new (sparse-aware find) scan_bytes
must give identical hit sets on the same files with the same canaries.

    docker run --rm --network none -v $PWD:/app -v <qdrant volume>:/scan/qdrant:ro -v <mem0 store dir>:/scan/mem0:ro \
        -w /app mge-e2e5:latest python scripts/check_scan_equivalence.py --big-sample 12

Canaries: the 75 target cores of E4's first chunk (Mem0, users 0-4, 3 arms, attempt 0), rebuilt from the config
with the experiment's own World/make_user. The old scan is slow on Qdrant's sparse 32 MB mmap files, so it runs on
every file under 10 MB plus a deterministic sample of the big ones; the new scan runs on all of them.
"""
import argparse
import random
import sys
import time
from pathlib import Path

sys.path[:0] = ["/app", "/app/e4-delete", "/app/tests"]
from harness import config as C  # noqa: E402
from harness.forensics import iter_files, scan_bytes  # noqa: E402
from harness.world import World  # noqa: E402
from e4_users import make_user  # noqa: E402
from test_scan_bytes import reference  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--big-sample", type=int, default=12)
ap.add_argument("--roots", nargs="+", default=["/scan/qdrant", "/scan/mem0"])
a = ap.parse_args()
cfg = C.load("e4-delete/config.yaml")
e = cfg["e4"]
world = World(seed=int(cfg.get("seed", 0)), n_customers=int(e["users"]) + int(e["background_users"]) + 1)
custs = list(world.customers.values())
cores = [c.core for arm in e["arms"] for i in range(int(e["user_block"]))
         for c in make_user(custs[i], (cfg["run_id"], f"mem0|{arm}|u{i}", 0)).canaries]
files = sorted(iter_files(a.roots))
small = [f for f in files if f.stat().st_size < 10 << 20]
big = [f for f in files if f.stat().st_size >= 10 << 20]
sample = sorted(random.Random(0).sample(big, min(a.big_sample, len(big))))
print(f"cores {len(cores)}; files {len(files)}: {len(small)} under 10 MB, {len(big)} big; old scan on {len(small)} small "
      f"+ {len(sample)} sampled big")
for label, fs in (("small", small), ("big-sample", sample)):
    t = time.monotonic(); new = scan_bytes([str(f) for f in fs], cores); tn = time.monotonic() - t
    t = time.monotonic(); old = reference([str(f) for f in fs], cores); to = time.monotonic() - t
    same = {k: sorted(v) for k, v in new.items()} == {k: sorted(v) for k, v in old.items()}
    hits = sum(len(v) for k, v in new.items() if k != "__unreadable__")
    print(f"{label}: identical={same}; (core, file) hits {hits}; cores hit {sum(1 for k, v in new.items() if v and k != '__unreadable__')}; "
          f"new {tn:.1f} s, old {to:.1f} s")
    if not same:
        print("DIFF", {k: (sorted(new[k]), sorted(old[k])) for k in new if sorted(new[k]) != sorted(old[k])})
st = {}
t = time.monotonic(); allnew = scan_bytes([str(f) for f in files], cores, stats=st); ta = time.monotonic() - t
print(f"new scan on all {len(files)} files: {ta:.1f} s; apparent {st['bytes'] / 2**30:.2f} GiB, read {st['scanned_bytes'] / 2**20:.1f} MiB; "
      f"(core, file) hits {sum(len(v) for k, v in allnew.items() if k != '__unreadable__')}")
