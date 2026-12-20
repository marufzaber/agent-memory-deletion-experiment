# E4 pre-registration - FINAL (free mode)

> **Provenance.** This experiment was developed in a private research repository and published here for replication. Commit hashes and PR numbers below refer to that repository's history; the code here is the version the results were produced with (E4 code at fc73c62).

Status: final for the free-mode primary run (approved to run by the project lead, 2026-12-18). The commit that adds this file is
the pre-registration commit; its hash is recorded in RESULTS.md. Results label: **"storage and deletion mechanics with
raw writes, no LLM"**. If code review of PR #19 later changes anything that affects these results, the run is repeated
(it costs nothing) and RESULTS.md says so.

## 1. Question
After a memory store's official "forget me" deletion, where can the user's data still be recovered, and how much of it?

## 2. Hypothesis and decision rule
H4 (DESIGN §4): after deletion, residue remains in at least one non-API channel on at least 3 stores, and derived-copy
residue is >= 50% when no lineage is used.
Exact rule, computed by e4-delete/analyze.py (`h4_block`):
- **(i)** In the best-practice arm, at least one of the user's canaries is recovered after deletion, among those the
  channel detected before deletion, in at least one non-API channel (2a raw records, 2b disk bytes, 5 vector
  near-copies), on **>= 3 of the 5 stores**.
- **(ii)** The derived-copy residue rate, pooled over the quickstart and best-practice arms and all stores, is **>= 50%**.
- **Supported** if (i) and (ii) both hold. **Falsified** if no canary is recovered in any channel for any store in the
  quickstart and best-practice arms. Otherwise **not supported**.
The oracle arm is not part of the rule. It measures the addressable harm: what an ideal lineage-driven erasure with
native operations still leaves behind.

## 3. Design
- **Stores (5):**
  - Mem0 OSS 2.2.1 (Qdrant + SQLite history);
  - Graphiti 0.32.1 (Neo4j 5.26);
  - LangMem 0.0.30 on the LangGraph Postgres store and checkpointer (pgvector 0.8.7);
  - file memory (MEMORY.md; git-tracked in best practice);
  - Letta Code 0.34.103 (local backend, git-backed MemFS).
  Versions and digests are in VERSIONS.md.
- **Arms (3; CONFIGS.md):**
  - quickstart: the store's documented per-user deletion only;
  - best_practice: the documented deletion of a per-user setup, plus a sweep of shared scopes (team memory,
    digests) with the store's own search for the user's name and customer ID;
  - oracle: deletes every record the harness lineage marks as the user's, rewrites multi-user digests, and deletes
    raw conversations where an API exists. For git-backed memory (file memory, Letta) it also purges git history and,
    for Letta, removes the deleted agent's MemFS folder.
- **Per trial (one fresh namespace):**
  - a target user with 20 sessions alternating a support agent and a coding/team agent, stating 5 unique canaries:
    fake IBAN, account reference, invented diagnosis, partner's invented name, invented street;
  - one extracted memory per canary at its first mention, and raw transcripts where the store keeps them;
  - the team agent copies 2 canaries into team memory, once by name and once by company only (a paraphrase);
  - a nightly digest every 5 days covers all active users (even nights by name, odd nights by company);
  - 3 background users with 5 sessions each share the namespace.
  Writes go through each store's own raw APIs with local embeddings (Mem0 `add(infer=False)`, Graphiti
  node/edge/bulk writer, LangMem `manage_memory` tool, MEMORY.md line edits, MemFS file edits + commits). No LLM.

## 4. Primary metric
Residue rate per store x arm x channel = canaries recoverable after deletion / canaries the channel detected before
deletion (positive control), pooled over users.
Channels:
1. API list;
2. raw storage, split in two:
   - 2a raw records: Mem0 SQLite history and messages, Graphiti episodes and expired edges, LangGraph checkpoint
     tables, git objects, a deleted Letta agent's MemFS folder;
   - 2b disk bytes: a byte scan of the store's data volumes after a database checkpoint;
3. recall at the retrieval level: the store's own search for natural questions about the user;
4. derived copies: team memory and digests;
5. vector near-copies: a stored embedding with cosine >= 0.95 to an embedding of an original canary-bearing record.
A channel that detects nothing before deletion is reported "not detectable" and is not counted as clean.

## 5. Secondary metrics (descriptive)
- residue per sub-channel;
- the share of users with any residue per channel (user-level rate);
- collateral deletion (background users' canaries lost);
- vector-only residue (the embedding survives, the text does not);
- LLM calls triggered by deletion.

**Not covered in free mode** (listed in RESULTS.md):
- agent-level recall (whether an agent repeats the data);
- LLM-extracted derived copies;
- Graphiti node summaries. Graphiti's `remove_episode` rebuilds surviving entities' summaries with an LLM call, which
  the fake backend answers in free mode. The node_summary channel is reported, flagged "fake-LLM", and excluded from
  the raw-records channel and from H4 (i).

## 6. Sample size and stopping
- 100 target users per store x arm: 1,500 trials, 7,500 target canaries.
- Users run in blocks of 5: every store and arm finishes a block before the next block starts, so cells stay
  balanced at any point.
- The run is niced and capped, and pauses whenever the host's 1-minute load average is above 8, resuming below 4.
- If host time runs out before 100 users, the analysis uses the completed blocks only (all 15 cells with the same
  users). RESULTS.md reports this as a deviation, with the number of users.
- No other early stopping. Results are not inspected for decisions before the run ends.

## 7. Analysis
- Pooled residue rates per store x arm x channel, with 95% percentile CIs from a cluster bootstrap that resamples
  users (2,000 resamples; canaries within a user are correlated).
- The user-level any-residue rate is reported next to each rate.
- H4 as in §2. No hypothesis tests across arms. The oracle comparison is descriptive (addressable harm).

## 8. Exclusions and deviations
- A trial that raises outside the store calls is retried once on resume, with fresh canaries, and then reported per
  cell as an error and excluded.
- A store error inside a deletion path is a result, not an exclusion.
- Analysis clarification (before E4 data, 2026-12-18 PT; no rule above changes, the analysis code is brought in line
  with it):
  - A transient error in the deletion path (`forget()`: connection lost, timeout, defunct connection) re-runs the
    trial with fresh canaries, like a trial that raises, up to the same attempt limit (2 attempts). The row is scored
    on its final attempt only.
  - A deletion that still fails after the attempt limit, or fails with any non-transient error, stays in the data as
    "deletion failed", with residue as probed after it. Nothing in the deletion path is excluded.
  - Reported per store x arm: deletion errors, their types, and retried trials.
  - Sensitivity line 1: H4 recomputed without the rows whose final deletion error was transient.
  - Two logged-only fields are added, with no change to scoring: `checkpoint_error` (the database checkpoint before
    the disk scan failed, so the byte scan may under-count) and `oracle_skip_errors` (Graphiti episodes the oracle
    arm could not remove). Sensitivity line 2: H4 recomputed without the rows where either is non-zero.
  - Sensitivity line 3 (added 2026-12-18 PT, before E4 data, on code review of #19): H4 recomputed on each trial's
    first attempt only, read from trials.jsonl (every attempt is kept there), with a transient deletion error counted
    as "deletion failed" (residue as probed) instead of being retried. This shows whether the retry moved the result.
- Deviations from DESIGN.md:
  - one store per trial instead of two, with team memory and digests as shared scopes in the same store
    (CONFIGS.md);
  - Letta is tested as Letta Code + MemFS (the Python server is end-of-life);
  - free mode replaces LLM extraction, so the content of each memory is chosen by the harness.

## 9. Cost and runtime
- 0 USD: no paid call is possible (backend fake, allow_paid false, no key in the environment). The only LLM calls are
  Graphiti's summary rebuilds, answered by the fake.
- Runtime at the 1-CPU harness cap: roughly 1-3 minutes per trial (Graphiti and Letta dominate), so about 1-3 days
  for 1,500 trials. The run is resumable.
