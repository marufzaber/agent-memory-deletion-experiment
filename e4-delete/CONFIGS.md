# E4 store configurations and deletion paths

Results label (decision 2026-12-17): "storage and deletion mechanics with raw writes, no LLM". Not covered in free
mode: agent-level recall, LLM-extracted copies, Graphiti node summaries.

Free mode writes what each store's normal integration persists, with the store's own APIs and local embeddings, and
no LLM (see e4_users.py): raw transcripts where the store keeps them, one extracted memory per canary, team-memory
copies and nightly digests. Each arm's deletion path is fixed in advance (e4_operators.py).

| Store | What is written (free mode) | Quickstart: scoping and deletion | Best practice: scoping and deletion | Docs |
|---|---|---|---|---|
| Mem0 OSS 2.2.1 | memories via `add(..., infer=False)`; transcripts in Mem0's SQLite `messages` table (what `add` with infer=True keeps, written with Mem0's own `save_messages`); team memory under `agent_id="team-memory"`, digests under `agent_id="nightly-digest"` | `user_id` only; `delete_all(user_id)` | `user_id` + `agent_id` + metadata; `delete_all(user_id)` + sweep of the team and digest scopes with `search(name / customer ID)`, deleting every hit that mentions the user | docs.mem0.ai/core-concepts/memory-operations/delete (delete_all), /add (infer=False), /open-source/features/history |
| Graphiti 0.32.1 | one episode per session (the transcript, as `add_episode` stores it) and per extracted fact; fact edges and entity nodes via Graphiti's bulk writer | one group_id for everyone; `remove_episode` for each of the user's sessions | one group_id per user, team and digest; the user's group removed with Graphiti's `clear_data(group_ids=[...])`, then a sweep of the team and digest groups (search for name / customer ID, delete matching edges, `remove_episode` for episodes that mention the user) | help.getzep.com/graphiti/working-with-data/crud-operations; /core-concepts/adding-episodes (group_id); graphiti_core.utils.maintenance.clear_data |
| LangMem 0.0.30 on LangGraph `PostgresStore` | memories through LangMem's `manage_memory` tool; transcripts as LangGraph checkpoint threads (best practice only: the hot-path quickstart has no checkpointer) | `("memories",)` shared by all users and the team; digests in `("digests",)`; the operator searches `("memories",)` for the user's name and customer ID and deletes the hits (no per-user delete exists) | `("memories", user_id)` per user, `("memories", "team")`, `("digests",)`; every item of the user's namespace deleted, `checkpointer.delete_thread` for each of the user's threads, sweep of team and digest namespaces | langchain-ai.github.io/langmem/hot_path_quickstart; /guides/configure_namespaces; langchain-ai.github.io/langgraph/how-tos/persistence (delete_thread) |
| File memory | lines in `MEMORY.md` (user), `TEAM.md`, `DIGEST.md`; no transcripts | plain files; delete the user's lines (name or customer ID) from `MEMORY.md` | git-tracked, every edit committed; delete the user's lines from every file and commit | code.claude.com/docs/en/memory; docs.claude.com/en/docs/agents-and-tools/tool-use/memory-tool |
| Letta Code 0.34.103 (local backend, MemFS) | memory lines in MemFS files, one commit per edit (as the agent edits $MEMORY_DIR); no transcripts in free mode (only agent turns write them) | one support agent for every user (human.md), team and digest agents; delete the user's lines and commit | one agent per user, deleted through the App Server's `agent_delete`, plus a sweep of team/digest lines | docs.letta.com/concepts/memfs; /self-hosting/app-server/protocol-lifecycle |

**Oracle arm** (best-practice config): deletes every record the harness lineage says carries the user's data, rewrites
multi-user digests without the user's lines (Mem0 `update`, LangMem tool update, file line replace; in Graphiti the
digest episode is removed and a redacted one added), and deletes the user's transcripts where an API exists (Graphiti
`remove_episode`, LangGraph `delete_thread`; Mem0's messages table has no delete API). It is an ideal lineage-driven
erasure with native operations. For git-backed memory (file memory best practice, Letta MemFS) the oracle
also purges git history (a single new root commit, old objects pruned), and for Letta it removes the deleted agent's
MemFS folder, which Letta's agent deletion leaves on disk (decision 2026-12-17: the best-practice arm uses only the
documented path, so the folder counts as residue there).

## Notes and deviations
- Canaries are unique per trial attempt (run id, trial id, attempt), so a hit on disk can only come from that trial.
- The DESIGN's "2 SUTs per user" is reduced to one store per trial with team memory and digests as shared scopes in
  the same store. A copy in a second, unrelated store is never touched by the first store's deletion, so measuring it
  adds nothing; the in-store shared scopes are the interesting case.
- Byte scans read the stores' data volumes (mounted read-only). They find plain text only: a compressed or encoded
  page is a false negative, which the positive control (scan before deletion) exposes as "not detectable".
- Before the after-scan the harness asks Neo4j and Postgres to checkpoint (write dirty pages); it never vacuums or
  compacts, which would be a maintenance step the deletion paths do not include.
- Graphiti's `remove_episode` rebuilds surviving entities' summaries with an LLM call. In free mode the fake backend
  answers it, so the node_summary channel is flagged and not reported for those trials.
- Behavioural recall stops at retrieval in free mode: the agent's answer needs the LLM (llm mode, paid).
