# Agent memory deletion experiment: does "forget me" really forget?

A pre-registered, reproducible experiment that tests whether AI agent memory stores actually remove a user's data after deletion. It plants private facts for synthetic users in five memory stores, deletes the user three different ways, then searches every place the data could survive.

**Result (1,500 trials, December 2026):** the hypothesis held.
- After the recommended deletion, **5 of 5 stores** still held the user's data outside the delete API.
- **60%** of copies made by other agents (team memory, digests) survived when nothing tracked where data was copied.
- Even a perfect, lineage-driven deletion left **readable text in 3 of 5 stores**: in history tables, database logs and dead rows on disk.
- The delete calls themselves work on what they target. What survives is copies, plus the storage below the API.

Full write-up: [e4-delete/RESULTS.md](e4-delete/RESULTS.md) · pre-registration: [e4-delete/PREREG.md](e4-delete/PREREG.md) · deletion paths and doc links per store: [e4-delete/CONFIGS.md](e4-delete/CONFIGS.md) · real-world reports: [DELETION-ISSUES.md](DELETION-ISSUES.md)

![Residue by channel](e4-delete/charts/residue_by_channel.png)

## What is tested

| | |
|---|---|
| **Stores** | Mem0 OSS 2.2.1 (Qdrant + SQLite), Graphiti 0.32.1 (Neo4j 5.26 Community), LangMem 0.0.30 (LangGraph Postgres store), file memory (MEMORY.md, git-tracked in best practice), Letta Code 0.34.103 (git-backed MemFS). Exact pins: [VERSIONS.md](VERSIONS.md). |
| **Deletion methods** | *quickstart*: the store's documented per-user delete. *best practice*: per-user scoping, documented delete, plus a search-and-delete sweep of shared memory for the user's name and ID. *oracle*: deletes every record the harness knows is the user's, using only the store's own operations, and rewrites git history. |
| **Per trial** | A target user states 5 unique fake facts (IBAN, account number, diagnosis, partner's name, street) over 20 sessions. A team agent copies 2 into team memory (one by name, one by company only), nightly digests mention the user, and 3 background users share the store. |
| **Where it looks** | 1 API list · 2a raw records (history tables, episodes, checkpoints, git objects) · 2b disk bytes (a byte scan of the stores' data volumes) · 3 the store's own search · 4 derived copies · 5 vector near-copies (cosine >= 0.95). Each place is probed before deletion as a positive control. |
| **Design** | 5 stores x 3 methods x 100 users = 1,500 trials, in blocks of 5 users so every cell stays balanced. 95% cluster-bootstrap CIs over users. |

**Free mode.** Memories are written with each store's raw API and local embedding models, with no LLM. No API key is needed and no paid call can happen. The one exception: Graphiti's `remove_episode` rebuilds summaries with an LLM call, which a built-in fake answers; that channel is flagged and excluded from the verdict.

## Run it

Needs Docker with Compose v2, about 10 GB of disk for the images and models, and 4+ CPU cores. The full run took about 16 hours on a shared 1-2 CPU budget; it is resumable.

```bash
# 1. Build the harness image (downloads pinned local models; a few GB)
HARNESS_IMAGE=mge:latest docker compose build harness

# 2. Mini-run: 1 user per store and method, against real stores (minutes)
HARNESS_IMAGE=mge:latest docker compose run --rm -T harness pytest -q tests/test_e4_minirun.py

# 3. Full run (1,500 trials; writes data/runs/e4-delete/primary-e4-free/; safe to stop and restart)
HARNESS_IMAGE=mge:latest docker compose run --rm -T harness python e4-delete/run.py --config e4-delete/config.yaml

# 4. Analysis: fills the tables and chart in e4-delete/RESULTS.md
HARNESS_IMAGE=mge:latest docker compose run --rm -T harness python e4-delete/analyze.py --trials data/runs/e4-delete/primary-e4-free/trials.parquet
```

Unit tests that need no stores: `pytest -q tests/test_e4_logging.py tests/test_scan_bytes.py tests/test_qdrant_retry.py`.

`scripts/run-primary.sh` is the runner used for the published run: it resumes after crashes and throttles the harness when the host is busy. It is optional.

## Layout

```
e4-delete/        the experiment: users and copies (e4_users.py), deletion paths (e4_operators.py),
                  probes (e4_probes.py), trial loop (deletion_residue.py), run.py, analyze.py, docs
harness/          shared harness: store adapters (stores/), byte-scan forensics, stats, fake LLM, config
tests/            unit tests and the end-to-end mini-run
scripts/          runner with load guard, trial status, scan equivalence check
config/           base configuration
```

The harness also contains code paths for paid LLM runs (`harness/llm.py`). They are off unless `llm.allow_paid: true` is set, and they read a key only from `MGE_EXP_ANTHROPIC_KEY`, never from `ANTHROPIC_API_KEY`. E4 never uses them.

## Limits

- The world is synthetic and deterministic, so most percentages reflect the design (60% = 3 of 5 facts, 33% = 1 of 3 copies). Read the results as *which* places keep data under *which* deletion, not as real-world rates.
- Disks are scanned right after deletion. Routine database maintenance (vacuum, compaction, log rotation) may reclaim some residue later; that is not tested.
- No LLM writes the memories. Real extraction paraphrases more, which would likely make name-based sweeps miss more, but that is untested.
- Recall is measured at retrieval, not in an agent's answer.

## License

MIT, see [LICENSE](LICENSE).
