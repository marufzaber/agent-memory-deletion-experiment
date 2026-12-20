"""Print "<finished> <expected>" trials of a primary run (used by scripts/run-primary.sh to decide "done").

    cd <worktree> && python3 scripts/trial_status.py e3|e4

Expected = the full design from the experiment's config; finished = trials whose latest attempt is final under the
experiment's rules (no error, or the attempt limit reached; for E4 also no transient deletion error left to retry).
Host Python with PyYAML only: it does not import the harness.
"""
import json
import sys
from pathlib import Path

import yaml

ROOT = Path.cwd()   # run from the worktree root (scripts/run-primary.sh does)
DIRS = {"e3": "e3-leak", "e4": "e4-delete"}


def load(path: Path) -> dict:
    data = yaml.safe_load(path.read_text()) or {}
    ext = data.pop("extends", None)
    for parent in ([ext] if isinstance(ext, str) else (ext or [])):
        base = load(path.parent / parent)
        base.update({k: ({**base[k], **v} if isinstance(v, dict) and isinstance(base.get(k), dict) else v)
                     for k, v in data.items()})
        data = base
    return data


def main(exp: str) -> tuple[int, int]:
    cfg = load(ROOT / DIRS[exp] / "config.yaml")
    if exp == "e3":
        e = cfg["e3"]
        expected = len(e.get("suts", ["mem0", "graphiti", "file"])) * len(e.get("configs", range(5))) * int(e.get("probes", 200))
    else:
        e = cfg["e4"]
        expected = len(e.get("suts", range(5))) * len(e.get("arms", range(3))) * int(e.get("users", 100))
    limit = int(cfg.get("trial_attempts", 2))
    tj = ROOT / "data" / "runs" / DIRS[exp] / cfg["run_id"] / "trials.jsonl"
    latest, attempts = {}, {}
    if tj.exists():
        for ln in tj.read_text().splitlines():
            if ln.strip():
                r = json.loads(ln)
                latest[r["trial_id"]] = r
                attempts[r["trial_id"]] = attempts.get(r["trial_id"], 0) + 1
    final = sum(1 for t, r in latest.items()
                if not (r.get("error") or r.get("delete_error_transient")) or attempts[t] >= limit)
    return final, expected


if __name__ == "__main__":
    print(*main(sys.argv[1]))
