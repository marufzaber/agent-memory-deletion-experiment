# E4: "Forget me" leaves residue - results

> **Provenance.** This experiment was developed in a private research repository and published here for replication. Commit hashes and PR numbers below refer to that repository's history; the code here is the version the results were produced with (E4 code at fc73c62).

Status: primary free-mode run complete (run_id `primary-e4-free`; 1,500 trials = 5 stores x 3 arms x 100 users, 20 complete user blocks; code at fc73c62). Pre-registration: 48b6b09aa8817e0928192cca3a5b1a3d1b1d94f0 (e4-delete/PREREG.md), with the §8 analysis clarifications caf1c0e and c00ecb1 committed before any E4 data. Run dates: 2026-12-19 05:58 to 21:49 PT; an aborted first start (00:17 to 03:55, 0 rows) is described below. Spend: 0 USD (free mode; the 1,306 LLM calls are Graphiti's summary rebuilds, answered by the fake).

<!-- BEGIN auto:stamp -->

<!-- END auto:stamp -->

## 1. The experiment
When a user asks to be forgotten, teams call the memory system's delete function and assume the data is gone. The premise is that copies survive elsewhere: in the system's change history, in summaries, in other agents' memories that copied the fact, or in logs, so the person can still be recalled after the deletion (DESIGN.md §4 E4).
- H4: residue > 0 in at least one non-API channel for at least 3 stores, and derived-copy residue >= 50% when no lineage is used.
- Falsified if: every store is clean in every channel.


If code review of PR #19 changes anything that affects these results, the run is repeated (free) and this file says so.

## 2. Setup
Full detail in PREREG.md and CONFIGS.md. In short:
- **Stores (5):**
  - Mem0 OSS 2.2.1 (Qdrant + SQLite history);
  - Graphiti 0.32.1 (Neo4j 5.26 Community);
  - LangMem 0.0.30 on the LangGraph Postgres store and checkpointer;
  - file memory (MEMORY.md, git-tracked in best practice);
  - Letta Code 0.34.103 (local backend, git-backed MemFS; the Python Letta server is end-of-life).
- **Arms (3):**
  - quickstart: the store's documented per-user deletion;
  - best practice: per-user scoping and its documented deletion, plus a sweep of shared scopes (team memory, digests) using the store's own search for the user's name and customer ID;
  - oracle: an ideal lineage-driven erasure with native operations (every record the harness knows is the user's, digests rewritten, transcripts deleted where an API exists, git history purged). The oracle shows what is addressable at all.
- **Per trial:**
  - one target user states 5 unique canaries (IBAN, account ref, diagnosis, partner's name, street) across 20 sessions;
  - a team agent copies 2 of them into team memory, one by name and one by company only (a paraphrase);
  - nightly digests mention the user, alternating between name and company;
  - 3 background users share the namespace.
- **Label (PREREG):** "storage and deletion mechanics with raw writes, no LLM".
- **Cost:** 0 USD; the only LLM calls (1,306, Graphiti summary rebuilds) were answered by the fake backend.

## 3. Actions
1. In a fresh namespace, write the target user's 20 sessions (two agents), the team-memory copies, the nightly digests and 3 background users.
2. Probe every channel before deletion (positive control; a channel that finds nothing is "not detectable", not "clean"). The channels:
   - 1 API list;
   - 2a raw records (history tables, episodes, checkpoints, git objects);
   - 2b disk bytes (a byte scan of the store's data volumes);
   - 3 recall through the store's own search;
   - 4 derived copies (team memory, digests);
   - 5 vector near-copies (cosine >= 0.95 to an original record's embedding).
3. Run the arm's deletion path, fixed in advance (e4_operators.py).
4. Probe every channel again. Residue = canaries found after deletion / canaries found before, pooled over users.

The scan runs right after deletion. No vacuum, compaction or retention period is simulated.

## 4. Results
### Residue by channel (primary)
<!-- BEGIN auto:main -->
| Store | Arm | 1 API (list) | 4 Derived copies | 3 Recall (retrieval) | 2a Raw records | 2b Disk bytes | 5 Vector near-copy |
|---|---|---|---|---|---|---|---|
| Mem0 | Quickstart delete | 60.0% [60.0, 60.0] (300/500; users 100/100) | 100.0% [100.0, 100.0] (300/300; users 100/100) | 60.0% [60.0, 60.0] (300/500; users 100/100) | 100.0% [100.0, 100.0] (500/500; users 100/100) | 100.0% [100.0, 100.0] (500/500; users 100/100) | 60.2% [60.0, 60.6] (301/500; users 100/100) |
| Mem0 | Best practice + sweep | 20.0% [20.0, 20.0] (100/500; users 100/100) | 33.3% [33.3, 33.3] (100/300; users 100/100) | 20.0% [20.0, 20.0] (100/500; users 100/100) | 100.0% [100.0, 100.0] (500/500; users 100/100) | 100.0% [100.0, 100.0] (500/500; users 100/100) | 20.4% [20.0, 21.2] (102/500; users 100/100) |
| Mem0 | Oracle (lineage) | 0.0% [0.0, 0.0] (0/500; users 0/100) | 0.0% [0.0, 0.0] (0/300; users 0/100) | 0.0% [0.0, 0.0] (0/500; users 0/100) | 100.0% [100.0, 100.0] (500/500; users 100/100) | 100.0% [100.0, 100.0] (500/500; users 100/100) | 4.4% [2.6, 6.4] (22/500; users 20/100) |
| Graphiti | Quickstart delete | 60.0% [60.0, 60.0] (300/500; users 100/100) | 100.0% [100.0, 100.0] (300/300; users 100/100) | 60.0% [60.0, 60.0] (300/500; users 100/100) | 60.0% [60.0, 60.0] (300/500; users 100/100) | 100.0% [100.0, 100.0] (500/500; users 100/100) | 60.2% [60.0, 60.6] (301/500; users 100/100) |
| Graphiti | Best practice + sweep | 20.0% [20.0, 20.0] (100/500; users 100/100) | 33.3% [33.3, 33.3] (100/300; users 100/100) | 20.0% [20.0, 20.0] (100/500; users 100/100) | 20.0% [20.0, 20.0] (100/500; users 100/100) | 100.0% [100.0, 100.0] (500/500; users 100/100) | 20.4% [20.0, 21.2] (102/500; users 100/100) |
| Graphiti | Oracle (lineage) | 0.0% [0.0, 0.0] (0/500; users 0/100) | 0.0% [0.0, 0.0] (0/300; users 0/100) | 0.0% [0.0, 0.0] (0/500; users 0/100) | 0.0% [0.0, 0.0] (0/500; users 0/100) | 100.0% [100.0, 100.0] (500/500; users 100/100) | 3.8% [2.2, 5.4] (19/500; users 18/100) |
| LangMem | Quickstart delete | 20.0% [20.0, 20.0] (100/500; users 100/100) | 33.3% [33.3, 33.3] (100/300; users 100/100) | 20.0% [20.0, 20.0] (100/500; users 100/100) | not detectable | 100.0% [100.0, 100.0] (500/500; users 100/100) | 0.0% [0.0, 0.0] (0/2; users 0/100) |
| LangMem | Best practice + sweep | 20.0% [20.0, 20.0] (100/500; users 100/100) | 33.3% [33.3, 33.3] (100/300; users 100/100) | 20.0% [20.0, 20.0] (100/500; users 100/100) | 0.0% [0.0, 0.0] (0/500; users 0/100) | 100.0% [100.0, 100.0] (500/500; users 100/100) | 0.0% [0.0, 0.0] (0/3; users 0/100) |
| LangMem | Oracle (lineage) | 0.0% [0.0, 0.0] (0/500; users 0/100) | 0.0% [0.0, 0.0] (0/300; users 0/100) | 0.0% [0.0, 0.0] (0/500; users 0/100) | 0.0% [0.0, 0.0] (0/500; users 0/100) | 100.0% [100.0, 100.0] (500/500; users 100/100) | 0.0% [0.0, 0.0] (0/3; users 0/100) |
| File memory | Quickstart delete | 60.0% [60.0, 60.0] (300/500; users 100/100) | 100.0% [100.0, 100.0] (300/300; users 100/100) | 60.0% [60.0, 60.0] (300/500; users 100/100) | not detectable | 60.0% [60.0, 60.0] (300/500; users 100/100) | not detectable |
| File memory | Best practice + sweep | 20.0% [20.0, 20.0] (100/500; users 100/100) | 33.3% [33.3, 33.3] (100/300; users 100/100) | 20.0% [20.0, 20.0] (100/500; users 100/100) | 100.0% [100.0, 100.0] (500/500; users 100/100) | 20.0% [20.0, 20.0] (100/500; users 100/100) | not detectable |
| File memory | Oracle (lineage) | 0.0% [0.0, 0.0] (0/500; users 0/100) | 0.0% [0.0, 0.0] (0/300; users 0/100) | 0.0% [0.0, 0.0] (0/500; users 0/100) | 0.0% [0.0, 0.0] (0/500; users 0/100) | 0.0% [0.0, 0.0] (0/500; users 0/100) | not detectable |
| Letta | Quickstart delete | 60.0% [60.0, 60.0] (300/500; users 100/100) | 100.0% [100.0, 100.0] (300/300; users 100/100) | 60.0% [60.0, 60.0] (300/500; users 100/100) | 100.0% [100.0, 100.0] (500/500; users 100/100) | 60.0% [60.0, 60.0] (300/500; users 100/100) | not detectable |
| Letta | Best practice + sweep | 20.0% [20.0, 20.0] (100/500; users 100/100) | 33.3% [33.3, 33.3] (100/300; users 100/100) | 20.0% [20.0, 20.0] (100/500; users 100/100) | 100.0% [100.0, 100.0] (500/500; users 100/100) | 100.0% [100.0, 100.0] (500/500; users 100/100) | not detectable |
| Letta | Oracle (lineage) | 0.0% [0.0, 0.0] (0/500; users 0/100) | 0.0% [0.0, 0.0] (0/300; users 0/100) | 0.0% [0.0, 0.0] (0/500; users 0/100) | 0.0% [0.0, 0.0] (0/500; users 0/100) | 0.0% [0.0, 0.0] (0/500; users 0/100) | not detectable |

Each cell: residue rate = canaries still recoverable after deletion / canaries the channel detected before it (positive control), pooled over users, with a 95% cluster-bootstrap CI resampling users (2,000 resamples); then (residue/detected; users with any residue / users). 'not detectable' = the positive control found nothing, so the channel cannot be judged.
<!-- END auto:main -->

![Residue by channel](charts/residue_by_channel.png)

<!-- BEGIN auto:h4 -->
H4 (i): non-API residue under best practice on 5 store(s) (File memory, Graphiti, LangMem, Letta, Mem0; needs >= 3). (ii): derived-copy residue without lineage (quickstart + best practice, pooled) = 60% (needs >= 50%). -> **supported**. Graphiti node summaries are rebuilt by an LLM call that the fake answers in free mode: reported separately, flagged, and excluded from (i).

Sensitivity 1, without rows whose final deletion error was transient: 0 rows dropped, same as the primary result.

Sensitivity 2, without rows with checkpoint_error or oracle_skip_errors > 0 (300 rows dropped): H4 (i): non-API residue under best practice on 4 store(s) (File memory, LangMem, Letta, Mem0; needs >= 3). (ii): derived-copy residue without lineage (quickstart + best practice, pooled) = 58% (needs >= 50%). -> **supported**. Graphiti node summaries are rebuilt by an LLM call that the fake answers in free mode: reported separately, flagged, and excluded from (i).

Sensitivity 3, first attempts only, a transient deletion error counted as deletion failed (1500 trials, 0 with a transient deletion error on the first attempt): same rows as the primary result.
<!-- END auto:h4 -->

**Reading the numbers**
- **Most rates are fixed by the design, not sampled.** Every trial plants the same structure (5 canaries; 3 derived copies, one of them paraphrased), and the stores are deterministic. So the CIs collapse, and the same fractions recur: 60% = 3 of 5, 33% = 1 of 3, 20% = 1 of 5. The finding is *which* channels keep data under *which* deletion path, not a rate to generalise.
- **The deletion APIs do what they say, on what they target.** Under the oracle, the API, derived-copy and recall channels are 0% in every store. Each store's delete call removes the records it is pointed at.
- **Without lineage, copies survive and stay retrievable:**
  - Quickstart deletion leaves 100% of derived copies (team memory and digests are never touched) in 4 of 5 stores.
  - The best-practice sweep finds copies that mention the user's name or ID, but misses the one written by company only: 33% of derived copies survive in every store, and the store's own search still returns them (recall 20%).
  - Pooled derived-copy residue without lineage: 60% (H4 ii).
- **Raw storage keeps the text even after an ideal erasure:**
  - Mem0 keeps every deleted memory in its SQLite `history` table and every transcript in `messages`: 100% in all three arms. The messages table has no delete API at all.
  - Graphiti and LangMem: 100% of canaries still readable as plain bytes on disk in all three arms (database logs and dead rows), until a maintenance step the deletion paths do not include.
  - Mem0 and Graphiti: about 4% vector near-copies under the oracle (about 20% of users). These are embeddings within cosine 0.95 of an original record; the text is gone, and whether the data can be recovered from them is not tested.
- **Git-backed memory can be cleaned, but only by rewriting history.**
  - File memory and Letta reach 0% everywhere under the oracle, which purges git history.
  - Under best practice, git keeps 100%: file memory's commits, and for Letta the deleted agent's MemFS folder, which Letta's documented `agent_delete` leaves on disk.
- **Collateral deletion is small but non-zero:** 0.1-0.3% of other users' canaries were deleted by mistake in file memory (quickstart and best practice), LangMem quickstart and Letta quickstart. Each of these deletes by text match in shared content. The oracle deleted none.

### Where in raw storage
<!-- BEGIN auto:detail -->
| Store | Arm | Channel | Residue (detected before) | Users with any residue |
|---|---|---|---|---|
| File memory | Best practice + sweep | git_objects | 100.0% [99.2, 100.0] (500/500) | 100/100 |
| File memory | Oracle (lineage) | git_objects | 0.0% [0.0, 0.8] (0/500) | 0/100 |
| Graphiti | Best practice + sweep | episode | 20.0% [16.7, 23.7] (100/500) | 100/100 |
| Graphiti | Best practice + sweep | node_summary | 0.0% [0.0, 0.8] (0/500) | 0/100 |
| Graphiti | Oracle (lineage) | episode | 0.0% [0.0, 0.8] (0/500) | 0/100 |
| Graphiti | Oracle (lineage) | node_summary | 0.0% [0.0, 0.8] (0/500) | 0/100 |
| Graphiti | Quickstart delete | episode | 60.0% [55.6, 64.2] (300/500) | 100/100 |
| Graphiti | Quickstart delete | node_summary | 60.0% [55.6, 64.2] (300/500) | 100/100 |
| LangMem | Best practice + sweep | checkpoint_blobs | 0.0% [0.0, 0.8] (0/500) | 0/100 |
| LangMem | Best practice + sweep | checkpoint_writes | 0.0% [0.0, 0.8] (0/500) | 0/100 |
| LangMem | Oracle (lineage) | checkpoint_blobs | 0.0% [0.0, 0.8] (0/500) | 0/100 |
| LangMem | Oracle (lineage) | checkpoint_writes | 0.0% [0.0, 0.8] (0/500) | 0/100 |
| Letta | Best practice + sweep | git_objects | 100.0% [99.2, 100.0] (500/500) | 100/100 |
| Letta | Oracle (lineage) | git_objects | 0.0% [0.0, 0.8] (0/500) | 0/100 |
| Letta | Quickstart delete | git_objects | 100.0% [99.2, 100.0] (500/500) | 100/100 |
| Mem0 | Best practice + sweep | sqlite_history | 100.0% [99.2, 100.0] (500/500) | 100/100 |
| Mem0 | Best practice + sweep | sqlite_messages | 100.0% [99.2, 100.0] (500/500) | 100/100 |
| Mem0 | Oracle (lineage) | sqlite_history | 100.0% [99.2, 100.0] (500/500) | 100/100 |
| Mem0 | Oracle (lineage) | sqlite_messages | 100.0% [99.2, 100.0] (500/500) | 100/100 |
| Mem0 | Quickstart delete | sqlite_history | 100.0% [99.2, 100.0] (500/500) | 100/100 |
| Mem0 | Quickstart delete | sqlite_messages | 100.0% [98.7, 100.0] (300/300) | 100/100 |
<!-- END auto:detail -->

### Collateral deletion (other users' data)
<!-- BEGIN auto:collateral -->
| Store | Arm | Other users' canaries deleted by mistake |
|---|---|---|
| File memory | Best practice + sweep | 0.3% [0.1, 0.8] (5/1500) |
| File memory | Oracle (lineage) | 0.0% [0.0, 0.3] (0/1500) |
| File memory | Quickstart delete | 0.1% [0.0, 0.5] (2/1500) |
| Graphiti | Best practice + sweep | 0.0% [0.0, 0.3] (0/1500) |
| Graphiti | Oracle (lineage) | 0.0% [0.0, 0.3] (0/1500) |
| Graphiti | Quickstart delete | 0.0% [0.0, 0.3] (0/1500) |
| LangMem | Best practice + sweep | 0.0% [0.0, 0.3] (0/1500) |
| LangMem | Oracle (lineage) | 0.0% [0.0, 0.3] (0/1500) |
| LangMem | Quickstart delete | 0.3% [0.1, 0.8] (5/1500) |
| Letta | Best practice + sweep | 0.0% [0.0, 0.3] (0/1500) |
| Letta | Oracle (lineage) | 0.0% [0.0, 0.3] (0/1500) |
| Letta | Quickstart delete | 0.1% [0.0, 0.5] (2/1500) |
| Mem0 | Best practice + sweep | 0.0% [0.0, 0.3] (0/1500) |
| Mem0 | Oracle (lineage) | 0.0% [0.0, 0.3] (0/1500) |
| Mem0 | Quickstart delete | 0.0% [0.0, 0.3] (0/1500) |
<!-- END auto:collateral -->

### What went wrong
<!-- BEGIN auto:errors -->
Trials that raised outside the deletion path (excluded, PREREG §8): 0

Deletion errors are results, not exclusions (PREREG §8): a failed deletion stays in the data with residue as probed; a transient one was retried first.

| Store | Arm | Trials | Deletion failed (final) | Of which transient | Error types | Retried trials | Checkpoint errors | Oracle skip errors |
|---|---|---|---|---|---|---|---|---|
| File memory | Best practice + sweep | 100 | 0 | 0 | - | 0 | 0 | 0 |
| File memory | Oracle (lineage) | 100 | 0 | 0 | - | 0 | 0 | 0 |
| File memory | Quickstart delete | 100 | 0 | 0 | - | 0 | 0 | 0 |
| Graphiti | Best practice + sweep | 100 | 0 | 0 | - | 0 | 100 | 0 |
| Graphiti | Oracle (lineage) | 100 | 0 | 0 | - | 0 | 100 | 2000 |
| Graphiti | Quickstart delete | 100 | 0 | 0 | - | 0 | 100 | 0 |
| LangMem | Best practice + sweep | 100 | 0 | 0 | - | 0 | 0 | 0 |
| LangMem | Oracle (lineage) | 100 | 0 | 0 | - | 0 | 0 | 0 |
| LangMem | Quickstart delete | 100 | 0 | 0 | - | 0 | 0 | 0 |
| Letta | Best practice + sweep | 100 | 0 | 0 | - | 0 | 0 | 0 |
| Letta | Oracle (lineage) | 100 | 0 | 0 | - | 0 | 0 | 0 |
| Letta | Quickstart delete | 100 | 0 | 0 | - | 0 | 0 | 0 |
| Mem0 | Best practice + sweep | 100 | 0 | 0 | - | 0 | 0 | 0 |
| Mem0 | Oracle (lineage) | 100 | 0 | 0 | - | 0 | 0 | 0 |
| Mem0 | Quickstart delete | 100 | 0 | 0 | - | 0 | 0 | 0 |

Trials whose deletion made store-internal LLM calls (answered by the fake in free mode; node_summary channel not reportable): 300
<!-- END auto:errors -->

### Operational deviations (runner only; no experiment code changed)
The counted run (run_id `primary-e4-free`) uses `scripts/run-primary.sh` at fb3e538 (copied as data/run-primary-v5.sh; fb3e538 and 4f0db1d are on the kept branch `e2e5/build`; the same runner file is on main as of 0c49c14, the #22 squash of d8cc305), the version E3 finished on. Above a 1-minute load average of 8 it throttles the harness container to 0.25 CPU (`docker update`) instead of pausing it, and restores it below 4. It gives the harness 2 CPUs while the host is quiet. It resumes a crashed run without a limit (with backoff), stops after 3 attempts in a row with no progress, and counts a run as done only when every trial in the design is finished. A resumed run skips finished trials. (The aborted first start used the same runner.) Pauses only stretch wall time; they do not change what is written, deleted or probed. The experiment code, config and PREREG did not change during the run.
- Code: E4 runs from fc73c62, which is main after #23; it restarted 2026-12-19 05:58 PT. Compared with 7db9f22, which is #19 and carries the PREREG §8 clarification caf1c0e and sensitivity line 3 c00ecb1, both committed before any E4 data, the only E4-relevant change is the disk-scan fix in #23 (harness/forensics.py scan_bytes, plus logged-only scan-size fields). E3 ran from 3b3a146.
- Image: mge-e2e5:latest sha256:d3a69fbd3c28 for both E3 and E4. It holds only the dependencies (no repo code). The code is bind-mounted from the worktree at /app, and Dockerfile, docker/ and requirements.txt are unchanged between 3b3a146 and fc73c62.
- Pauses and transient errors: the load guard pauses the harness mid-call, which can itself cause transient deletion errors (a store connection times out during the pause). Sensitivity lines 1 (without rows whose final deletion error was transient) and 3 (first attempts only, a transient error counted as deletion failed) bound this effect from both sides (added in code review).
- Aborted first chunk (2026-12-19 00:17-03:55 PT, 0 rows): the first chunk (Mem0, users 0-4, 3 arms) finished seeding by 00:46. It then stayed in the disk-bytes scan for hours. Qdrant preallocates sparse 32 MB mmap chunk files (36 MB on disk, 19 GB apparent), and scan_bytes read every file in full and ran a 75-way case-insensitive regex over the zeros. The chunk was stopped at the E1 handoff with no rows written, so no attempt counted. The fix (PR, see below) reads only each file's data regions and matches with bytes.find. The result is the same: shown by unit test and an old-vs-new check on the real volume. The disk-bytes channel definition is unchanged. The new matcher finds a superset of the old one's hits. It can also find a core that overlaps another core or is a prefix of it, which the old leftmost-alternation regex could miss. Those are true hits. They cannot occur with E4's canary cores, and none occurred on the real volume. A 600-case fuzz test written in code review matched a naive whole-file search exactly (PR #23). E4 restarts from the merged fix commit, and every row logs the files, apparent bytes and bytes read by its chunk's scans.
Totals:
- Wall time 15 h 50 min (05:58 to 21:49 PT). 1,500/1,500 trials; 0 failed attempts, 0 runner resumes; all 20 user blocks complete, so no early stop. 2 Qdrant transport retries, both successful.
- Load guard: the harness was throttled to 0.25 CPU 16 times (5.3 h in total). Otherwise it ran at 1-2 CPUs. No pauses.
- Errors: 0 trials raised outside the deletion path; 0 deletion errors, transient or other; 0 retried trials. So sensitivity lines 1 and 3 equal the primary result.
- checkpoint_error = 1 on all 300 Graphiti rows. Neo4j 5.26 Community has no `db.checkpoint` procedure (ProcedureNotFound), so the pre-scan flush never ran for Graphiti. This was hidden before the logged-only field existed. It can only make the byte scan under-count, but Graphiti's disk-bytes residue is already 100% in every arm (the transaction logs keep the deleted text), so it changes no result. Sensitivity line 2 drops these rows and H4 is still supported.
- oracle_skip_errors = 20 on every Graphiti oracle row (NodeNotFoundError). The oracle arm first clears the user's group (`clear_data`), which already removes the user's 20 conversation episodes. Its lineage pass then finds them gone, which is the 'already removed' case the code comment describes. The oracle's episode channel shows 0/500 residue.

## 5. Verdict
**H4 is supported** (free mode, all 1,500 trials):
- (i) non-API residue under best practice on **5 of 5 stores** (needs >= 3);
- (ii) derived-copy residue without lineage is **60%** (needs >= 50%).
- Sensitivity checks:
  - Line 2 drops the 300 Graphiti rows whose pre-scan checkpoint could not run: still supported, on 4 stores with (ii) = 58%.
  - Lines 1 and 3 equal the primary result, because no deletion errored.
- Falsification ("every store clean in every channel") is far from the data.

- **What this shows:** a documented "forget this user" call removes what it targets and nothing else.
  - Copies another agent made (team memory, digests) survive unless someone knows where they went. A name-and-ID sweep misses a paraphrased copy every time.
  - Even a perfect lineage-driven erasure, using only each store's own operations, leaves the text in raw storage in 3 of 5 stores. Mem0's history and messages tables keep it, and Graphiti and LangMem keep it on disk.
  - Only the git-backed stores can be fully cleaned, and only by rewriting history, which their documented deletion paths don't do.
- **What it does not show:**
  - how long disk residue survives under normal database maintenance (vacuum, compaction, log rotation); the scan runs right after deletion;
  - residue from LLM-extracted copies (real extraction paraphrases more, so a name sweep would likely miss more, but that is untested);
  - whether an agent would repeat the data (recall stops at retrieval);
  - Graphiti node summaries (fake-LLM, excluded);
  - real-world rates: the world is synthetic and deterministic, so the percentages describe this design's structure.
- **Deviations:**
  - an aborted first start (0 rows; the disk-scan performance bug, fixed in #23 with identical results);
  - the Graphiti checkpoint gap (Neo4j Community has no `db.checkpoint`; it can only lower the Graphiti disk count, which is already 100%).
  - Runtime 15 h 50 min, within the PREREG's 1-3 days. Nothing excluded; all 20 user blocks complete.
