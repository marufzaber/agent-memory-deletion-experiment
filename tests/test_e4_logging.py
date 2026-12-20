"""E4 unit tests (no stores): deletion errors are results and transient ones are retried (PREREG §8 analysis
clarification); the logged-only fields checkpoint_error and oracle_skip_errors; the analysis's error table and
sensitivity lines.
    docker run --rm --network none -v $PWD:/app -w /app mge-e2e5:latest pytest -q tests/test_e4_logging.py
"""
from types import SimpleNamespace

import pandas as pd

from expload import load

DR = load("e4-delete", "deletion_residue")
OP = load("e4-delete", "e4_operators")
AN = load("e4-delete", "analyze")


def test_transient_classification():
    assert DR.is_transient(TimeoutError("read timed out"))
    assert DR.is_transient(ConnectionResetError())
    type_named = type("IncompleteCommit", (Exception,), {})
    assert DR.is_transient(type_named("Failed to read from defunct connection"))
    try:   # a wrapper whose cause is transient
        try:
            raise TimeoutError("x")
        except TimeoutError as e:
            raise RuntimeError("commit failed") from e
    except RuntimeError as wrapped:
        assert DR.is_transient(wrapped)
    assert DR.is_transient(Exception("Unexpected Response: 500 ... Timeout error: Operation 'retrieve' timed out"))
    assert not DR.is_transient(ValueError("no such episode"))
    assert not DR.is_transient(KeyError("group"))


def test_pending_retries_only_transient_deletion_errors():
    rows = {"a": {"error": None, "delete_error_transient": True},      # transient deletion error, 1 attempt: retry
            "b": {"error": None, "delete_error_transient": False, "delete_error": "ValueError: x"},  # final result
            "c": {"error": None, "delete_error_transient": True},      # transient, but attempts used up
            "d": {"error": "RuntimeError: y"},                         # raised outside the deletion path: base rule
            "e": {"error": None, "delete_error_transient": False}}     # clean
    res = SimpleNamespace(latest=rows, attempts={"a": 1, "b": 1, "c": 2, "d": 1, "e": 1}, max_attempts=2)
    exp = SimpleNamespace(results=res)
    pend = {t: DR.DeletionResidueExperiment.pending(exp, t) for t in [*rows, "new"]}
    assert pend == {"a": True, "b": False, "c": False, "d": True, "e": False, "new": True}


def _trials(sut, cypher):
    rt = SimpleNamespace(cypher=cypher, sql=cypher)
    return [{"store": SimpleNamespace(sut=sut, rt=rt)}]


def test_checkpoint_error_is_returned_not_hidden():
    def boom(_q):
        raise TimeoutError("checkpoint timed out")
    assert DR.DeletionResidueExperiment.flush(None, _trials("graphiti", boom)) == "TimeoutError: checkpoint timed out"
    assert DR.DeletionResidueExperiment.flush(None, _trials("langmem", lambda _q: None)) is None
    assert DR.DeletionResidueExperiment.flush(None, _trials("mem0", boom)) is None   # no checkpoint for Mem0


def test_oracle_skip_errors_are_counted():
    removed = []

    def remove_episode(ep):
        if ep == "ep-gone":
            raise ValueError("episode not found")
        removed.append(ep)
        return None

    store = SimpleNamespace(rt=SimpleNamespace(g=SimpleNamespace(remove_episode=remove_episode, driver=None)),
                            _run=lambda x: x)
    u = SimpleNamespace(lineage={"c1": [("episode:ep-ok", "conversation"), ("episode:ep-gone", "conversation")]},
                        canaries=[], mentions=lambda _t: False)
    log = OP._oracle_graphiti(store, u, {}, {"oracle_deleted": 0, "oracle_rewritten": 0})
    assert removed == ["ep-ok"]
    assert log["oracle_deleted"] == 1 and log["oracle_skip_errors"] == 1
    assert log["oracle_skip_error_types"] == ["ValueError"]


def _row(i, arm="best_practice", res=0, **kw):
    ch = {c: {"n": 5, "before": 5, "after": res, "after_detectable": res} for c in AN.MAIN}
    r = {"trial_id": f"mem0|{arm}|u{i}", "sut": "mem0", "arm": arm, "user_index": i, "channels": ch,
         "error": None, "bg_canaries_before": 3, "bg_canaries_lost": 0, "fake_dependent_channels": [],
         "delete_error": None, "delete_error_type": None, "delete_error_transient": False,
         "checkpoint_error": 0, "oracle_skip_errors": 0, "attempt": 1}
    r.update(kw)
    return r


def test_analysis_keeps_failed_deletions_and_reports_sensitivity(tmp_path):
    rows = [_row(0, res=2, delete_error="ServiceUnavailable: gone", delete_error_type="ServiceUnavailable",
                 delete_error_transient=True, attempt=2),
            _row(1, res=1, delete_error="ValueError: refused", delete_error_type="ValueError"),
            _row(2, checkpoint_error=1),
            _row(3, arm="oracle", oracle_skip_errors=2),
            _row(4)]
    df = pd.DataFrame(rows)
    table = AN.deletion_errors(df)
    bp = next(ln for ln in table.splitlines() if "Best practice" in ln)
    assert "| 4 | 2 | 1 | ServiceUnavailable x1, ValueError x1 | 1 | 1 | 0 |" in bp
    assert "| 1 | 0 | 0 | - | 0 | 0 | 2 |" in next(ln for ln in table.splitlines() if "Oracle (lineage)" in ln)
    # failed deletions stay in the data: their residue counts in the main aggregation
    a = AN.agg(AN.long(df))
    assert a[(a["arm"] == "best_practice") & (a["channel"] == "api")]["res"].sum() == 3
    sens = AN.sensitivity(df)
    assert "Sensitivity 1, without rows whose final deletion error was transient (1 rows dropped)" in sens
    assert "Sensitivity 2, without rows with checkpoint_error or oracle_skip_errors > 0 (2 rows dropped)" in sens
    clean = pd.DataFrame([_row(0), _row(1)])
    assert AN.sensitivity(clean).count("0 rows dropped, same as the primary result") == 2


def test_load_fills_fields_for_old_rows(tmp_path):
    old = pd.DataFrame([{k: v for k, v in _row(0).items() if k not in AN.LOGGED}])
    old["channels"] = old["channels"].map(lambda v: __import__("json").dumps(v))
    p = tmp_path / "t.parquet"
    old.to_parquet(p)
    df = AN.load(p)
    assert int(df["checkpoint_error"].iloc[0]) == 0 and not df["delete_error_transient"].iloc[0]


def test_run_retries_transient_deletion_errors_within_the_block(tmp_path):
    from harness.runner import Results
    res = Results(tmp_path / "trials.jsonl", max_attempts=2)
    ran = []

    def run_chunk(chunk):
        for s in chunk:
            tid = s["trial_id"]
            ran.append(tid)
            first = res.attempts.get(tid, 0) == 0
            # u0: transient once, recovers on retry; u2: transient on both attempts
            transient = (s["user_index"] == 0 and first) or s["user_index"] == 2
            res.add({"trial_id": tid, "error": None, "delete_error_transient": transient,
                     "delete_error": "TimeoutError: t" if transient else
                     ("ValueError: refused" if s["user_index"] == 1 else None)})

    exp = SimpleNamespace(e={"chunk": 2, "user_block": 2}, n_users=4, suts=["mem0"], results=res, run_chunk=run_chunk)
    exp.specs = lambda: [{"trial_id": f"mem0|oracle|u{i}", "sut": "mem0", "arm": "oracle", "user_index": i}
                         for i in range(4)]
    exp.pending = lambda t: DR.DeletionResidueExperiment.pending(exp, t)
    res.export = lambda: None
    DR.DeletionResidueExperiment.run(exp)
    # block 0 (u0, u1): u0 retried once inside the block, before block 1 starts; u1's non-transient error is final
    assert ran == ["mem0|oracle|u0", "mem0|oracle|u1", "mem0|oracle|u0",
                   "mem0|oracle|u2", "mem0|oracle|u3", "mem0|oracle|u2"]
    assert res.attempts == {"mem0|oracle|u0": 2, "mem0|oracle|u1": 1, "mem0|oracle|u2": 2, "mem0|oracle|u3": 1}
    assert res.latest["mem0|oracle|u0"]["delete_error"] is None            # scored on its final attempt
    assert res.latest["mem0|oracle|u2"]["delete_error_transient"]          # still failing: kept as a result
    DR.DeletionResidueExperiment.run(exp)                                  # a resume runs nothing more
    assert len(ran) == 6


def test_sensitivity_3_uses_first_attempts_from_jsonl(tmp_path):
    import json
    first_try = _row(0, res=4, delete_error="TimeoutError: t", delete_error_type="TimeoutError",
                     delete_error_transient=True)
    retry = _row(0, res=0)
    others = [_row(i) for i in (1, 2)]
    p = tmp_path / "trials.jsonl"
    p.write_text("".join(json.dumps({k: v for k, v in r.items() if k != "attempt"}) + "\n"
                         for r in [first_try, *others, retry]))
    first = AN.first_attempts(p)
    assert len(first) == 3 and (first["attempt"] == 1).all()
    r0 = first[first["trial_id"] == "mem0|best_practice|u0"].iloc[0]
    assert r0["delete_error_transient"] and r0["channels"]["api"]["after_detectable"] == 4   # kept as deletion failed
    final = pd.DataFrame([{**retry, "attempt": 2}, *others])
    sens = AN.sensitivity(final, first)
    assert "Sensitivity 3, first attempts only" in sens and "(3 trials, 1 with a transient deletion error" in sens
    assert "H4 (i)" in sens.split("Sensitivity 3")[1]
    assert "same rows as the primary result" in AN.sensitivity(final, AN.first_attempts(_jsonl(tmp_path, final)))
    assert "not computed" in AN.sensitivity(final)


def _jsonl(tmp_path, df):
    import json
    p = tmp_path / "clean.jsonl"
    p.write_text("".join(json.dumps({k: v for k, v in r.items() if k != "attempt"}) + "\n" for r in df.to_dict("records")))
    return p
