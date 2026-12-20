"""E4 runner CLI.

  python e4-delete/run.py --config e4-delete/config.mini.yaml
Reruns resume: finished trials are skipped.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]

from harness import config as C  # noqa: E402
from deletion_residue import DeletionResidueExperiment  # noqa: E402


def main(argv: list[str] | None = None) -> DeletionResidueExperiment:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default=str(HERE / "config.yaml"))
    ap.add_argument("--set", action="append", default=[], help="override, e.g. e4.users=10")
    a = ap.parse_args(argv)
    exp = DeletionResidueExperiment(C.load(a.config, a.set))
    exp.run()
    print(f"{len(exp.results.rows)} trials in {exp.results.path}; LLM calls: {exp.llm.calls}; "
          f"spend this run: {exp.meter.run_total:.4f} USD")
    return exp


if __name__ == "__main__":
    main()
