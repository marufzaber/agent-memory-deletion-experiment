# E4: "Forget me" leaves residue

`DeletionResidueExperiment` (deletion_residue.py): per trial a fresh namespace with a target user, background
users, team-memory copies and nightly digests (e4_users.py); the arm's deletion path (e4_operators.py); probes of
every channel before and after (e4_probes.py), including byte scans of the stores' data volumes (mounted read-only
at /scan/...). Free mode makes no paid call (Graphiti's remove_episode summary rebuild is answered by the fake LLM
and flagged).

    HARNESS_IMAGE=mge-e2e5:latest docker compose -p mge-e2e5 run --rm -T -e OMP_NUM_THREADS=2 harness \
        nice -n 15 pytest -q tests/test_e4_minirun.py
    ... harness nice -n 15 python e4-delete/run.py --config e4-delete/config.yaml   # full free run, with a go
    ... harness python e4-delete/analyze.py --trials data/runs/e4-delete/primary-e4-free/trials.parquet

Files: PREREG.md (pre-registration), CONFIGS.md (deletion paths, doc links), RESULTS.md (auto blocks), charts/.
