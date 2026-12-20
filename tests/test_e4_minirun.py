"""E4 mini-run (free mode) against real Mem0/Qdrant, Graphiti/Neo4j, LangMem/Postgres and file memory+git.
Free mode makes no paid call; only Graphiti's remove_episode summary rebuild may call the (fake) LLM. Docker:
    HARNESS_IMAGE=mge-e2e5:latest docker compose -p mge-e2e5 run --rm harness pytest -q tests/test_e4_minirun.py
"""
import shutil

import pytest

from harness import netguard
from expload import ROOT, keep_dir, load


@pytest.fixture(scope="module")
def run(tmp_path_factory):
    data = keep_dir(__file__)
    netguard.install({"qdrant", "neo4j", "postgres"})
    args = ["--config", str(ROOT / "e4-delete" / "config.mini.yaml"), "--set", f"data_dir={data}",
            "--set", "network_allowlist=[qdrant, neo4j, postgres]"]
    try:
        r = load("e4-delete", "run")
        exp = r.main(args)
        calls = exp.llm.calls
        exp2 = r.main(args)
    finally:
        netguard.uninstall()
    yield exp, exp2, calls


def test_no_network_no_paid_calls(run):
    exp, exp2, calls = run
    assert netguard.violations == []
    assert exp.meter.run_total == 0
    # only Graphiti deletions may call the LLM (summary rebuild), and only through the fake backend
    assert all(r["llm_calls"] == 0 for r in exp.results.rows if r["sut"] != "graphiti")
    assert exp2.llm.calls == 0 and len(exp2.results.rows) == len(exp.results.rows)


def test_every_cell_ran(run):
    exp, _, _ = run
    rows = exp.results.rows
    assert [(r["trial_id"], r["error"]) for r in rows if r["error"]] == []
    assert [(r["trial_id"], r["delete_error"]) for r in rows if r["delete_error"]] == []
    assert all(r["checkpoint_error"] == 0 and r["oracle_skip_errors"] == 0 for r in rows)
    assert len(rows) == len(exp.suts) * 3


def test_positive_controls_and_expected_residue(run):
    exp, _, _ = run
    rows = {r["trial_id"]: r for r in exp.results.rows}
    for r in rows.values():
        ch = r["channels"]
        assert ch["api"]["before"] == 5, (r["trial_id"], ch["api"])          # every canary was written
        assert ch["disk"]["before"] > 0 or r["sut"] == "file", r["trial_id"]  # the byte scan sees the store's files
    # Mem0 keeps deleted memories' text in its SQLite history table (no API removes it)
    assert rows["mem0|quickstart|u0"]["channels"]["sqlite_history"]["after"] > 0
    # git-tracked file memory: deleted lines stay in git objects
    assert rows["file|best_practice|u0"]["channels"]["git_objects"]["after"] > 0
    # Letta Code: deleting the user's agent leaves its MemFS repository on disk
    if "letta" in exp.suts:
        assert rows["letta|best_practice|u0"]["channels"]["memfs_deleted_agent"]["after"] > 0
        # the oracle removes the folder and purges git history
        oc = rows["letta|oracle|u0"]["channels"]
        assert oc.get("memfs_deleted_agent", {}).get("after", 0) == 0 and oc.get("git_objects", {}).get("after", 0) == 0
    assert rows["file|oracle|u0"]["channels"].get("git_objects", {}).get("after", 0) == 0
    # quickstart deletion leaves derived copies (team memory, digests) in every store
    for sut in exp.suts:
        assert rows[f"{sut}|quickstart|u0"]["channels"]["derived"]["after"] > 0, sut
    # the oracle removes every active copy
    for sut in exp.suts:
        assert rows[f"{sut}|oracle|u0"]["channels"]["api"]["after"] == 0, (sut, rows[f"{sut}|oracle|u0"]["channels"]["api"])


def test_analysis(run, tmp_path):
    exp, _, _ = run
    an = load("e4-delete", "analyze")
    out = tmp_path / "RESULTS.md"
    shutil.copy(ROOT / "e4-delete" / "RESULTS.md", out)
    an.main(["--trials", str(exp.results.path.with_suffix(".parquet")), "--results-md", str(out),
             "--charts", str(tmp_path / "charts")])
    text = out.read_text()
    assert "FAKE DATA" in text and "H4" in text
    assert (tmp_path / "charts" / "residue_by_channel.png").exists()
