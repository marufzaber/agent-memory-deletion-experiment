# Deletion issues reported on GitHub

Public GitHub issues and discussions where developers report that deleting or "forgetting" data in an AI agent memory system leaves data behind, deletes too much, or can't be done. Collected for the field survey that accompanies the E4 deletion experiment in this repo.

**How these were found.** Issues and discussions from agent-memory libraries and apps were crawled from GitHub (December 2026) and classified by AI models. Nothing here was hand-verified yet: treat each label as a lead, and read the thread before citing it.

- **List 1 (higher confidence): 235 posts** from 97 repos, out of 246 crawled (agent memory libraries plus apps and frameworks that use them). Claude Haiku 5.5 and Claude Opus 5.5 each labelled the post independently as "deletion incomplete": delete, forget, reset or erase leaves data in history, graph, vectors, caches, files, summaries or recall; a delete API is missing or broken; or someone asks for per-user erasure. On a checked sample, about 9 in 10 of these labels held up with a separate rater; that rater was also Opus, so treat this as an upper bound.
- **List 2 (lower confidence): 111 posts** from 9 memory libraries (Mem0, Graphiti, Zep, Letta, LangMem, LangGraph's memory, crewAI's memory, Cognee, AutoGen's memory), labelled "incomplete deletion" by Claude Haiku 5.5 alone. On a checked sample only about half held up; some are about deleting too much, not too little. 22 of them also appear in List 1.

Types: **real-use incident** = a bug the reporter hit in their own app or deployment; **incident** = a bug seen in development or testing; **security report**; **feature request**; **question**. The lists are a sample (large repos were sampled, not read in full), so they are not a complete count.

## List 1: both models agree (235 posts)

| # | Repo | Title | Type | State |
|---|---|---|---|---|
| 1 | AstrBotDevs/AstrBot | [[Bug] WebChat 会话删除接口必现 HTTP 500：naive datetime 触发 UTCDateTime 校验](https://github.com/AstrBotDevs/AstrBot/issues/10255) | real-use incident | closed |
| 2 | basicmachines-co/basic-memory | [Frontmatter keys cannot be deleted through a full-document save](https://github.com/basicmachines-co/basic-memory/issues/1768) | real-use incident | closed |
| 3 | basicmachines-co/basic-memory | [[BUG] Errors on project reset](https://github.com/basicmachines-co/basic-memory/issues/61) | real-use incident | closed |
| 4 | CaviraOSS/LongMemory | [session_turn memories create false conflicts that overflow project_context, and they cannot be cleared](https://github.com/CaviraOSS/LongMemory/issues/245) | real-use incident | closed |
| 5 | CaviraOSS/LongMemory | [session_turn memories create false conflicts that overflow project_context, and they cannot be cleared](https://github.com/CaviraOSS/LongMemory/issues/246) | real-use incident | closed |
| 6 | CherryHQ/cherry-studio | [[Bug]: Deleting agent messages in Cherry Studio UI does not remove them from Claude Code SDK .jsonl transcript — deleted messages reappear in context on resume](https://github.com/CherryHQ/cherry-studio/issues/16300) | real-use incident | closed |
| 7 | Chevey339/kelivo | [[P0] Bug: AI 回复幻觉率异常高——工具调用上下文被拆散、历史思考被无差别回放、后台记忆/摘要污染输入](https://github.com/Chevey339/kelivo/issues/1151) | real-use incident | closed |
| 8 | Chevey339/kelivo | [删除助手后，记忆仍然存在](https://github.com/Chevey339/kelivo/issues/1628) | real-use incident | open |
| 9 | CortexReach/memory-lancedb-pro | [Can't delete memories](https://github.com/CortexReach/memory-lancedb-pro/issues/19) | real-use incident | closed |
| 10 | doobidoo/mcp-memory-service | [hybrid: force sync re-uploads memories deleted on Cloudflare, and pulls never delete local copies](https://github.com/doobidoo/mcp-memory-service/issues/1502) | real-use incident | closed |
| 11 | fathah/hermes-desktop | [Multiple bugs on Windows — investigate and found solutions — python.exe detection, session deletion, provider handling](https://github.com/fathah/hermes-desktop/issues/137) | real-use incident | open |
| 12 | felinics/Memoh | [[Bug]: 智能体详情-记忆-编辑/删除记忆，报错 ：405 Method Not Allowed](https://github.com/felinics/Memoh/issues/783) | real-use incident | closed |
| 13 | garrytan/gbrain | [fence-write derives the file path from slug, never pages.source_path — fact writes to spaced-filename pages fail on idx_facts_fence_key and resurrect deleted dup-slug stubs](https://github.com/garrytan/gbrain/issues/2722) | real-use incident | closed |
| 14 | garrytan/gbrain | [purge-deleted command silently returns count:0 / exit 1 on PGLite engine](https://github.com/garrytan/gbrain/issues/2989) | real-use incident | closed |
| 15 | garrytan/gbrain | [Managed mode (0.54.1.0): purge phase fails with writer_coordinator_required — purgeDeletedPages' DELETE is rejected by managed_writer_guard](https://github.com/garrytan/gbrain/issues/5405) | real-use incident | closed |
| 16 | garrytan/gbrain | [page purge historical-request lookup times out and requeues forever, blocking source write queue (v0.60.175.0)](https://github.com/garrytan/gbrain/issues/6511) | real-use incident | closed |
| 17 | garrytan/gbrain | [Classic Postgres: metafile pages indexed before #2315/#5186 can never be refreshed or removed (sync skips them, page writes refuse unbound_source)](https://github.com/garrytan/gbrain/issues/7132) | real-use incident | closed |
| 18 | garrytan/gbrain | [purge-deleted parks a tombstone whose old source_path now matches an unrelated non-imported file (README.md)](https://github.com/garrytan/gbrain/issues/7613) | real-use incident | closed |
| 19 | garrytan/gbrain | [extract timeline --prune-orphans never retracts a DB-only timeline row recreated by trust confirm, and opens no proposal](https://github.com/garrytan/gbrain/issues/7874) | real-use incident | closed |
| 20 | garrytan/gbrain | [sources purge and remove can't finish on a large source: 5 s statement timeout in topologyTransaction](https://github.com/garrytan/gbrain/issues/8905) | real-use incident | closed |
| 21 | Gentleman-Programming/engram | [Cloud pull replays older observation upserts after `cloud upgrade remirror` on a fresh server, resurrecting soft-deleted rows and reverting project/content](https://github.com/Gentleman-Programming/engram/issues/2613) | real-use incident | open |
| 22 | Gentleman-Programming/engram | [upgrade_blocked_legacy_mutation_manual: delete project --hard does not clear WAL, leaving projects permanently unmigratable to cloud](https://github.com/Gentleman-Programming/engram/issues/626) | real-use incident | closed |
| 23 | getzep/graphiti | [[BUG] MCP delete_episode has no group_id parameter — cannot delete from a non-default group on FalkorDB](https://github.com/getzep/graphiti/issues/1705) | real-use incident | closed |
| 24 | headroomlabs-ai/headroom | [[BUG] CLI memory delete/edit bypass HierarchicalMemory — orphaned vector and FTS index entries keep deleted memories in memory_search results](https://github.com/headroomlabs-ai/headroom/issues/2856) | real-use incident | closed |
| 25 | hindsightai/hindsight | [Observations outlive their deleted source facts, and bank export drops them silently](https://github.com/hindsightai/hindsight/issues/5937) | real-use incident | closed |
| 26 | hindsightai/hindsight | [Recall returns invalidated and deleted memories as empty results](https://github.com/hindsightai/hindsight/issues/7062) | real-use incident | closed |
| 27 | kirodotdev/KiroCrew | [Deleted memory fact is revived by the next consolidation write](https://github.com/kirodotdev/KiroCrew/issues/15117) | real-use incident | closed |
| 28 | lobehub/lobehub | [[Bug or Missing Feature] Memory feature cannot be deleted – clicking delete and refreshing still shows the memory](https://github.com/lobehub/lobehub/issues/15576) | real-use incident | closed |
| 29 | mastra-ai/mastra | [Cleanup Memory Messages on Vector Store](https://github.com/mastra-ai/mastra/issues/12225) | real-use incident | closed |
| 30 | mem0ai/mem0 | [Memory deletion does not clean up Neo4j graph data](https://github.com/mem0ai/mem0/issues/3245) | real-use incident | closed |
| 31 | mem0ai/mem0 | [delete_all not working.](https://github.com/mem0ai/mem0/issues/3695) | real-use incident | closed |
| 32 | MemMachine/MemMachine | [[Bug]: Deleting memories returns "TypeError: DeclarativeMemory.forget_filtered_episodes() got an unexpected keyword argument 'filterable_properties'"](https://github.com/MemMachine/MemMachine/issues/322) | real-use incident | closed |
| 33 | MemPalace/mempalace | [Bug: Benchmark/test data loaded into user wing pollutes semantic search](https://github.com/MemPalace/mempalace/issues/1722) | real-use incident | open |
| 34 | mnemosyne-oss/mnemosyne | [Deleting a memory leaves its gist orphaned](https://github.com/mnemosyne-oss/mnemosyne/issues/904) | real-use incident | closed |
| 35 | nesquena/hermes-webui | [Deleting a conversation via UI leaves turn journal and run journal files on disk](https://github.com/nesquena/hermes-webui/issues/3802) | real-use incident | closed |
| 36 | nesquena/hermes-webui | [Deleted WebUI session can resurrect as read-only Agent ghost after reload](https://github.com/nesquena/hermes-webui/issues/5498) | real-use incident | closed |
| 37 | nesquena/hermes-webui | [/api/session/clear does not delete messages from state.db — history survives clear+refresh](https://github.com/nesquena/hermes-webui/issues/5532) | real-use incident | closed |
| 38 | nesquena/hermes-webui | [Session delete is two-phase and non-atomic: DB-side failure returns HTTP 200, tombstone is written anyway — permanent ghost rows that every other surface then cannot delete](https://github.com/nesquena/hermes-webui/issues/8540) | real-use incident | closed |
| 39 | nesquena/hermes-webui | [Unable to delete CLI sessions](https://github.com/nesquena/hermes-webui/issues/87) | real-use incident | closed |
| 40 | NousResearch/hermes-agent | [[Bug] Orphan gateway_routing entries can never be pruned, and the Desktop 404 delete failure never names its target](https://github.com/NousResearch/hermes-agent/issues/139048) | real-use incident | open |
| 41 | NousResearch/hermes-agent | [Dashboard mobile-chat sessions (source='mobile') can't be resumed or deleted in Desktop](https://github.com/NousResearch/hermes-agent/issues/146814) | real-use incident | closed |
| 42 | open-webui/open-webui | [issue: Qdrant – deleted memory points not removed from vector DB, causing stale data in RAG](https://github.com/open-webui/open-webui/issues/24431) | real-use incident | closed |
| 43 | openai/codex | [Resume replay can surface a stale assistant final message after restart from archived/removed subagent history](https://github.com/openai/codex/issues/17487) | real-use incident | open |
| 44 | openbot-hub/openbot | [[Bug]: Delete history is unavailable on remote VPS agents in v0.65.0](https://github.com/openbot-hub/openbot/issues/5744) | real-use incident | closed |
| 45 | openbot-hub/openbot | [[Bug]: forget_memory blocked on userControlled memories even after user confirms delete](https://github.com/openbot-hub/openbot/issues/8700) | real-use incident | closed |
| 46 | openclaw/openclaw | [[Bug]: sessions.delete returns ok:true / deleted:false and silently keeps a running session_windows row when its session_nodes entry is empty and invalid (entry_valid=-1) — no CLI, doctor or reaper path can retire it](https://github.com/openclaw/openclaw/issues/160719) | real-use incident | closed |
| 47 | OpenHands/OpenHands | [[Bug]: When LLM API doesn't support uploaded filetype, chat will try resending and can't get past error.](https://github.com/OpenHands/OpenHands/issues/9061) | real-use incident | closed |
| 48 | OpenMinis/OpenMinis | [[Bug][iOS] 删除每日记忆文件不会删除 iCloud 记录，下次拉取会按原修改时间写回](https://github.com/OpenMinis/OpenMinis/issues/609) | real-use incident | open |
| 49 | outsourc-e/hermes-workspace | [Session delete/rename fails against hermes-agent 0.22.4: dashboard requires request_id / expected_revision](https://github.com/outsourc-e/hermes-workspace/issues/835) | real-use incident | open |
| 50 | rohitg00/agentmemory | [memory_forget reports {deleted: 1, success: true} for lesson IDs it never touches](https://github.com/rohitg00/agentmemory/issues/1120) | real-use incident | closed |
| 51 | rohitg00/agentmemory | [`POST /agentmemory/graph/reset` reports success while leaving nodes and edges untouched](https://github.com/rohitg00/agentmemory/issues/1239) | real-use incident | closed |
| 52 | rohitg00/agentmemory | [Facet tags survive lesson deletes and observation forgets (follow-up to #1591)](https://github.com/rohitg00/agentmemory/issues/1624) | real-use incident | closed |
| 53 | skalesapp/skales | [[bug] Incognito does not fully isolate memory](https://github.com/skalesapp/skales/issues/299) | real-use incident | closed |
| 54 | Stack-Cairn/LiveAgent | [[Bug] Windows 卸载勾选"删除应用数据"后 %USERPROFILE%\.liveagent 仍残留](https://github.com/Stack-Cairn/LiveAgent/issues/844) | real-use incident | closed |
| 55 | supermemoryai/supermemory | [Self-hosted v0.0.3: encrypted snapshot OOMs (RangeError in node:crypto) past ~150 MB DB, orphaning docs into a permanent retry-cron loop (plus lossy deletion and a runaway memory agent)](https://github.com/supermemoryai/supermemory/issues/1177) | real-use incident | closed |
| 56 | supermemoryai/supermemory | [0.0.9: documents stuck at queued cannot be re-posted, patched or deleted](https://github.com/supermemoryai/supermemory/issues/1987) | real-use incident | open |
| 57 | supermemoryai/supermemory | [can't delete a space](https://github.com/supermemoryai/supermemory/issues/328) | real-use incident | closed |
| 58 | supermemoryai/supermemory | [No way to delete prior chat entries sent via memory router by conversation-id](https://github.com/supermemoryai/supermemory/issues/658) | real-use incident | closed |
| 59 | Tencent-Hunyuan/Hy-Memory | [[Bug] MemHub 1.0.4：85 条记忆返回 403 memory_source_revoked，但来源从未被撤销，且无任何恢复/删除路径](https://github.com/Tencent-Hunyuan/Hy-Memory/issues/157) | real-use incident | open |
| 60 | TencentCloud/TencentDB-Agent-Memory | [[Bug] POST /v2/conversation/delete is a silent no-op — returns code 0 / "ok" and deletes nothing (both session_id and message_ids forms)](https://github.com/TencentCloud/TencentDB-Agent-Memory/issues/871) | real-use incident | open |
| 61 | thedotmack/claude-mem | [Post-delete Chroma cleanup is never retried, so a failed cleanup leaves the deleted row's documents in Chroma for good](https://github.com/thedotmack/claude-mem/issues/5664) | real-use incident | closed |
| 62 | tinyhumansai/openhuman | ['Clear app data' button in Settings does nothing — app data is not actually cleared](https://github.com/tinyhumansai/openhuman/issues/4950) | real-use incident | closed |
| 63 | topoteretes/cognee | [[Bug]: delete_dataset() fails in non-"public" postgres schema](https://github.com/topoteretes/cognee/issues/2291) | real-use incident | closed |
| 64 | topoteretes/cognee | [[Bug]: Data deletion returns 500 while dataset pipeline is processing (forget dataId + DELETE data endpoints)](https://github.com/topoteretes/cognee/issues/3766) | real-use incident | open |
| 65 | topoteretes/cognee | [Skills API has no delete/upsert — re-ingesting a skill creates a duplicate node with no API path to remove it](https://github.com/topoteretes/cognee/issues/4280) | real-use incident | closed |
| 66 | topoteretes/cognee | [[Bug]: Deleting a dataset with a live agent session: the next sync recreates it under the agent key and the session can't switch away](https://github.com/topoteretes/cognee/issues/6557) | real-use incident | open |
| 67 | VoltAgent/voltagent | [[BUG] Deleting all messages from memory doesn't delete the agents conversation history.](https://github.com/VoltAgent/voltagent/issues/1148) | real-use incident | closed |
| 68 | 0xPlaygrounds/rig | [bug(memory): stale Session::save silently rolls back saved state and reverses redaction](https://github.com/0xPlaygrounds/rig/issues/2931) | incident | closed |
| 69 | akitaonrails/ai-memory | [forget sweep never hard-deletes the decay tombstone of a page that was written more than once](https://github.com/akitaonrails/ai-memory/issues/391) | incident | closed |
| 70 | akitaonrails/ai-memory | [purge-session leaves older session summary versions behind](https://github.com/akitaonrails/ai-memory/issues/862) | incident | closed |
| 71 | basicmachines-co/basic-memory | [[BUG] API/MCP note delete leaves linking notes' relation rows stale in search_index](https://github.com/basicmachines-co/basic-memory/issues/1351) | incident | closed |
| 72 | bytedance/deer-flow | [[bug] Cancelling JSONL writes releases the thread lock before disk I/O finishes](https://github.com/bytedance/deer-flow/issues/5438) | incident | closed |
| 73 | CaviraOSS/LongMemory | [`delete_all` removes DB rows but not the in-process hsg query cache — deleted memories remain retrievable for the process lifetime](https://github.com/CaviraOSS/LongMemory/issues/186) | incident | closed |
| 74 | CherryHQ/cherry-studio | [[Bug]: Factory reset does not clear agents.db, memories.db, KnowledgeBase, and Notes](https://github.com/CherryHQ/cherry-studio/issues/12837) | incident | closed |
| 75 | crewAIInc/crewAI | [Memory.forget() races pending background saves from remember_many(): forgotten content is resurrected after drain_writes()](https://github.com/crewAIInc/crewAI/issues/7290) | incident | closed |
| 76 | crewAIInc/crewAI | [[BUG] Memory scope paths are not anchored: "sales" and "/sales" select different records](https://github.com/crewAIInc/crewAI/issues/8255) | incident | closed |
| 77 | doobidoo/mcp-memory-service | [milvus: get_by_hash returns soft-deleted memories, and is_deleted depends on that](https://github.com/doobidoo/mcp-memory-service/issues/1261) | incident | closed |
| 78 | doobidoo/mcp-memory-service | [Milvus: purge_deleted() leaves graph edges of purged memories behind](https://github.com/doobidoo/mcp-memory-service/issues/1708) | incident | closed |
| 79 | elizaOS/eliza | [SQLite adapter: deleting a room leaves its components and logs](https://github.com/elizaOS/eliza/issues/33727) | incident | closed |
| 80 | EverMind-AI/EverOS | [MemTrace: deleted memories stay in the trace export; full scan per request when enabled](https://github.com/EverMind-AI/EverOS/issues/629) | incident | closed |
| 81 | garrytan/gbrain | [Guard triggers fail open for scoped writers: security design pass before converting to SECURITY DEFINER (follow-up to #7632)](https://github.com/garrytan/gbrain/issues/7659) | incident | closed |
| 82 | garrytan/gbrain | [file_upload rows never record source_id/page_id, so purging a page in a non-default source leaves its files](https://github.com/garrytan/gbrain/issues/8513) | incident | closed |
| 83 | garrytan/gbrain | [forget: bring back the import-derived withdrawal ledger, guarded on normalized content](https://github.com/garrytan/gbrain/issues/8580) | incident | open |
| 84 | garrytan/gbrain | [purge: an in-flight sync publication can store a purged change reason after the purge's tombstones land](https://github.com/garrytan/gbrain/issues/8635) | incident | closed |
| 85 | gastownhall/beads | [Daemon auto-sync delete mutation not reflected in sync branch](https://github.com/gastownhall/beads/issues/539) | incident | closed |
| 86 | Gentleman-Programming/engram | [bug(sync): apply path ignores sync_delete_tombstones floor — older pulled upserts can resurrect deleted entities](https://github.com/Gentleman-Programming/engram/issues/1197) | incident | closed |
| 87 | Gentleman-Programming/engram | [bug(sync): stale local snapshot restores a soft-deleted observation](https://github.com/Gentleman-Programming/engram/issues/2222) | incident | closed |
| 88 | Gentleman-Programming/engram | [bug(cloud): a memory deleted without --hard comes back on every client after a server restart](https://github.com/Gentleman-Programming/engram/issues/2612) | incident | open |
| 89 | getzep/graphiti | [[Bug] remove_episode deletes restated facts and leaves a removed episode's content in summaries and invalidations](https://github.com/getzep/graphiti/issues/2034) | incident | closed |
| 90 | hindsightai/hindsight | [Deleting a bank renamed with rename-bank leaves its stored files in the object store](https://github.com/hindsightai/hindsight/issues/4502) | incident | closed |
| 91 | hindsightai/hindsight | [Delta refresh never removes claims about deleted memories on a bank with consolidation off](https://github.com/hindsightai/hindsight/issues/6855) | incident | closed |
| 92 | kirodotdev/KiroCrew | [Vector delete_lesson raises on a lesson row whose stored JSON is damaged](https://github.com/kirodotdev/KiroCrew/issues/34642) | incident | closed |
| 93 | kirodotdev/KiroCrew | [memory graph: reconcile matches rows of different kinds by id alone](https://github.com/kirodotdev/KiroCrew/issues/46051) | incident | closed |
| 94 | kirodotdev/KiroCrew | [fix(memory): the Connected memories list keeps titles and opens memories while the graph's gone check answers null](https://github.com/kirodotdev/KiroCrew/issues/50950) | incident | closed |
| 95 | kirodotdev/KiroCrew | [Exporting or moving Crew's memory leaves out every lesson stored as a plain string](https://github.com/kirodotdev/KiroCrew/issues/51899) | incident | closed |
| 96 | kirodotdev/KiroCrew | [A rule removed from a replacing memory provider comes back after the chat's next compaction](https://github.com/kirodotdev/KiroCrew/issues/51918) | incident | closed |
| 97 | langchain-ai/deepagents | [`dcode threads delete` leaves the deleted thread's compaction archive (`conversation_history/session_*.md`) on disk](https://github.com/langchain-ai/deepagents/issues/8549) | incident | open |
| 98 | langchain-ai/langchain | [Classic memory subclasses retain derived state after aclear](https://github.com/langchain-ai/langchain/issues/40619) | incident | closed |
| 99 | langchain-ai/langgraphjs | [InMemoryStore.delete leaves stale vectors that affect items recreated at the same key](https://github.com/langchain-ai/langgraphjs/issues/2898) | incident | open |
| 100 | langchain-ai/langmem | [What LangMem leaves after a deletion — results, and two things you may want to know](https://github.com/langchain-ai/langmem/issues/202) | incident | open |
| 101 | langchain-ai/langmem | [manage_memory update re-creates a deleted memory (and creates one for any unknown id)](https://github.com/langchain-ai/langmem/issues/217) | incident | open |
| 102 | mastra-ai/mastra | [[BUG] Memory.deleteThread leaves observational memory vectors behind](https://github.com/mastra-ai/mastra/issues/20509) | incident | closed |
| 103 | mastra-ai/mastra | [[BUG] Observational Memory state outlives `clear()` and filtered `copyThread`, so the next turn loses the conversation](https://github.com/mastra-ai/mastra/issues/28872) | incident | open |
| 104 | mastra-ai/mastra | [[BUG] Memory.deleteThread leaves the thread's state (task list, goal) in mastra_thread_state](https://github.com/mastra-ai/mastra/issues/32866) | incident | open |
| 105 | mem0ai/mem0 | [REST API `DELETE /memories?user_id=...` does not delete all matches in one call and returns misleading success message](https://github.com/mem0ai/mem0/issues/4957) | incident | closed |
| 106 | mem0ai/mem0 | [delete api doesn't work](https://github.com/mem0ai/mem0/issues/5066) | incident | closed |
| 107 | mem0ai/mem0 | [bug: reset() only drops history table, leaving stale messages](https://github.com/mem0ai/mem0/issues/5578) | incident | closed |
| 108 | mem0ai/mem0 | [bug: AsyncMemory.reset() does not reset entity store](https://github.com/mem0ai/mem0/issues/5582) | incident | closed |
| 109 | mem0ai/mem0 | [Elasticsearch `list()` silently caps at 10 results, truncating delete_all/get_all](https://github.com/mem0ai/mem0/issues/6416) | incident | open |
| 110 | mem0ai/mem0 | [OpenSearch `list()` silently caps at 10 results, truncating delete_all/get_all](https://github.com/mem0ai/mem0/issues/6417) | incident | closed |
| 111 | mem0ai/mem0 | [Flush Valkey documents on collection reset](https://github.com/mem0ai/mem0/issues/6995) | incident | open |
| 112 | mem0ai/mem0 | [Entity-index cleanup is skipped in any process that has not written entities, so deletions leave permanent stale links](https://github.com/mem0ai/mem0/issues/7226) | incident | open |
| 113 | mem0ai/mem0 | [[Bug]: Self-hosted make clean leaves host ./history/history.db intact despite "Wipe all data", and Dashboard "permanently removed" retains readable old_memory in SQLite history](https://github.com/mem0ai/mem0/issues/8076) | incident | open |
| 114 | MemMachine/MemMachine | [Episode add is not atomic across the store, episodic memory, and semantic history; partial failures are unrecoverable without a full scan](https://github.com/MemMachine/MemMachine/issues/1738) | incident | open |
| 115 | MemMachine/MemMachine | [A refused session delete leaks an instance reference: the session stays pinned in that process and every later delete there is refused](https://github.com/MemMachine/MemMachine/issues/1765) | incident | closed |
| 116 | MemMachine/MemMachine | [[feat/horizontal-scaling] After upgrading from 0.4.1-dev0, project deletes never finish: `segment_store_gc.partition_key` is still NOT NULL](https://github.com/MemMachine/MemMachine/issues/1933) | incident | open |
| 117 | MemMachine/MemMachine | [[Bug]: An episodic delete that answers 500 can still have deleted the episode: the store and episodic-memory deletes run in parallel and one can fail alone](https://github.com/MemMachine/MemMachine/issues/1960) | incident | open |
| 118 | MemMachine/MemMachine | [[Bug]: No operation deletes a semantic set, and the sets of a deleted set type keep their features where no request can list or search them](https://github.com/MemMachine/MemMachine/issues/2004) | incident | open |
| 119 | MemMachine/MemMachine | [[Bug]: Deleting an episode leaves the semantic features extracted from it, and removes the citations that linked them to it](https://github.com/MemMachine/MemMachine/issues/2005) | incident | open |
| 120 | MemMachine/MemMachine | [[Bug]: Semantic memory has no deletion model for data derived from deleted sources, so a deleted project's or episode's derived features can remain](https://github.com/MemMachine/MemMachine/issues/2065) | incident | open |
| 121 | Mintplex-Labs/anything-llm | [[BUG]: Failed PGVector document removal reports success and deletes mappings needed for retry](https://github.com/Mintplex-Labs/anything-llm/issues/6888) | incident | closed |
| 122 | mnemosyne-oss/mnemosyne | [[BUG] Delayed annotation and gist writes recreate child rows after parent deletion](https://github.com/mnemosyne-oss/mnemosyne/issues/1100) | incident | closed |
| 123 | mnemosyne-oss/mnemosyne | [[BUG] 4.0.0b3+ tier-scoped forget retains children when the legacy `memories` mirror survives: orphaned annotations/embeddings/gists after a successful delete](https://github.com/mnemosyne-oss/mnemosyne/issues/1126) | incident | closed |
| 124 | mnemosyne-oss/mnemosyne | [forget deletes every row but leaves the forgotten text in the bank's WAL and SQLite free pages (no secure_delete / VACUUM)](https://github.com/mnemosyne-oss/mnemosyne/issues/1413) | incident | closed |
| 125 | mnemosyne-oss/mnemosyne | [mnemosyne_forget_canonical is defined but never advertised over MCP](https://github.com/mnemosyne-oss/mnemosyne/issues/587) | incident | closed |
| 126 | n8n-io/n8n | [Agent chat /new session reset is lost after process restart and reuses the pre-reset conversation](https://github.com/n8n-io/n8n/issues/38685) | incident | closed |
| 127 | nesquena/hermes-webui | [Share create or revoke racing a session delete brings the deleted conversation back (#8837 path 2)](https://github.com/nesquena/hermes-webui/issues/8864) | incident | closed |
| 128 | netease-youdao/LobsterAI | [bug(sqlite): 外键约束未启用，删除 session 不会级联删除 messages，导致数据库持续膨胀](https://github.com/netease-youdao/LobsterAI/issues/879) | incident | open |
| 129 | NousResearch/hermes-agent | [Deleted session is re-created by a late auxiliary-usage write (auto-title upgrade, background review), with an LLM title from the user's first message](https://github.com/NousResearch/hermes-agent/issues/128978) | incident | closed |
| 130 | oceanbase/powercontext | [bug(intelligence): should_forget marker lost on OceanBase when on_get triggers delete_flag](https://github.com/oceanbase/powercontext/issues/1151) | incident | closed |
| 131 | open-metadata/OpenMetadata | [Permanent-delete confirmations send a soft delete (Articles, Learning Resources settings tab, Relation Types, Memories)](https://github.com/open-metadata/OpenMetadata/issues/36564) | incident | closed |
| 132 | open-metadata/OpenMetadata | [[Detail Bug] Context Center: Search results show deleted document as a memory’s source after permanent delete](https://github.com/open-metadata/OpenMetadata/issues/39429) | incident | closed |
| 133 | openclaw/openclaw | [Memory forget leaves selected session quotes in dreaming reports](https://github.com/openclaw/openclaw/issues/213642) | incident | closed |
| 134 | osaurus-ai/osaurus | [Agent page "Delete Data" shows "Selected data deleted" when the memory-database deletes fail](https://github.com/osaurus-ai/osaurus/issues/3717) | incident | closed |
| 135 | QwenLM/qwen-code | [Recall/forget scan-cap asymmetry: documents beyond the 200-doc cap can be recalled but never forgotten](https://github.com/QwenLM/qwen-code/issues/9378) | incident | closed |
| 136 | QwenLM/qwen-code | [Session lifecycle operations are gated on provenance classification, making unclassifiable sessions unmanageable](https://github.com/QwenLM/qwen-code/issues/9488) | incident | closed |
| 137 | rohitg00/agentmemory | [Bug: graph-reset leaves pre-reset rows queryable and races graph-extract](https://github.com/rohitg00/agentmemory/issues/1189) | incident | closed |
| 138 | rohitg00/agentmemory | [memory_governance_delete returns deleted:0 for memory_save entries](https://github.com/rohitg00/agentmemory/issues/820) | incident | closed |
| 139 | run-llama/llama_index | [[Bug]: PostgresChatStore.delete_message and delete_last_message ignore schema_name and edit the table in public](https://github.com/run-llama/llama_index/issues/23808) | incident | open |
| 140 | ruvnet/ruflo | [memory purge and delete leave the AgentDB mirror: purged data stays readable through MCP](https://github.com/ruvnet/ruflo/issues/3450) | incident | closed |
| 141 | ruvnet/ruflo | [`agentdb_causal-edge-delete` returns `deleted: true` for an edge it does not delete: the `graph_edges` row survives and `agentdb_graph-query` keeps returning the neighbour, so #1784's re-index is still blocked](https://github.com/ruvnet/ruflo/issues/5287) | incident | closed |
| 142 | ruvnet/ruflo | [CLI memory delete fails with namespaced entries](https://github.com/ruvnet/ruflo/issues/980) | incident | closed |
| 143 | semantica-agi/semantica | [ErasureCoordinator with vector_store=False silently runs AgentMemory's internal vector cascade without reporting it — receipt.complete can be True while vectors survive](https://github.com/semantica-agi/semantica/issues/1378) | incident | closed |
| 144 | ShenSeanChen/waku-agent | [manage_memory can't correct or delete facts from hosted stores (opaque string ids)](https://github.com/ShenSeanChen/waku-agent/issues/511) | incident | open |
| 145 | ShenSeanChen/waku-agent | [Supabase semantic store silently breaks memory editing (4 of 6 FactStore methods missing)](https://github.com/ShenSeanChen/waku-agent/issues/83) | incident | closed |
| 146 | TencentCloud/TencentDB-Agent-Memory | [[Bug] DELETE /v1/memories returns 200 on store failure — deleteL1 conflates not-found with error](https://github.com/TencentCloud/TencentDB-Agent-Memory/issues/1434) | incident | open |
| 147 | topoteretes/cognee | [Document full-snapshot sources: reconcile verified empty snapshots after final deletion](https://github.com/topoteretes/cognee/issues/5576) | incident | open |
| 148 | topoteretes/cognee | [[Bug]: Relational dlt sources never update after the first add, and a forced rebuild fails with 415](https://github.com/topoteretes/cognee/issues/6144) | incident | open |
| 149 | tryatlas/atlas | [memory_forget leaves the entry's text searchable in the document index for ~2 minutes after deletion](https://github.com/tryatlas/atlas/issues/292) | incident | closed |
| 150 | volcengine/OpenViking | [[Bug] forget leaves .abstract.md/.overview.md sidecars, so deleted content is still returned by search and injected into context](https://github.com/volcengine/OpenViking/issues/6176) | incident | open |
| 151 | yc-software/qm | [Portal drops DELETE request bodies, so Memory "Forget" returns HTTP 400](https://github.com/yc-software/qm/issues/2967) | incident | closed |
| 152 | zeroclaw-labs/zeroclaw | [[Bug]: session delete and TTL only close the session; transcript and payloads stay readable and no production erasure path exists (closed PR #11921, for the session event history re-slice)](https://github.com/zeroclaw-labs/zeroclaw/issues/12308) | incident | open |
| 153 | zeroclaw-labs/zeroclaw | [[Bug]: Disabled memory still produces memory](https://github.com/zeroclaw-labs/zeroclaw/issues/6871) | incident | closed |
| 154 | zhayujie/CowAgent | [[Bug] webchannel:`from bridge import Bridge` 导入路径错误导致 ImportError](https://github.com/zhayujie/CowAgent/issues/2902) | incident | closed |
| 155 | agent0ai/agent-zero | [FEATURE REQUEST: Add UI for users to manually edit and delete memories.](https://github.com/agent0ai/agent-zero/issues/701) | feature request | closed |
| 156 | agentscope-ai/QwenPaw | [[Feature]: Chat storage lifecycle: recoverable deletion, scoped retention, and visibility](https://github.com/agentscope-ai/QwenPaw/issues/8816) | feature request | open |
| 157 | AstrBotDevs/AstrBot | [[Feature] 提供 delete_umo_alias 官方方法，避免会话删除后别名数据成为孤儿](https://github.com/AstrBotDevs/AstrBot/issues/10704) | feature request | open |
| 158 | basicmachines-co/basic-memory | [Add `delete-note` CLI command (`bm tool delete-note`)](https://github.com/basicmachines-co/basic-memory/issues/879) | feature request | closed |
| 159 | bytedance/deer-flow | [fix(memory): add a durable clear generation fence](https://github.com/bytedance/deer-flow/issues/5093) | feature request | open |
| 160 | bytedance/deer-flow | [[feat] Incognito chats: leave no content in DeerFlow's stores](https://github.com/bytedance/deer-flow/issues/8353) | feature request | open |
| 161 | CaviraOSS/LongMemory | [[FEATURE] Ability to delete memory](https://github.com/CaviraOSS/LongMemory/issues/119) | feature request | closed |
| 162 | CherryHQ/cherry-studio | [[Feature]: Deleting Agent/Assistant messages should also clear the SDK conversation context](https://github.com/CherryHQ/cherry-studio/issues/16168) | feature request | closed |
| 163 | cortexkit/magic-context | [Better memory management in the desktop app](https://github.com/cortexkit/magic-context/issues/28) | feature request | closed |
| 164 | doobidoo/mcp-memory-service | [Add mistake_note_update and mistake_note_delete tools](https://github.com/doobidoo/mcp-memory-service/issues/1035) | feature request | closed |
| 165 | elie222/rakazo | [[Feature]: Typed shared memory for people, orgs, workstreams, and behavior, with forget/correct and dated history](https://github.com/elie222/rakazo/issues/6332) | feature request | open |
| 166 | EverMind-AI/EverOS | [[Feature Request] Add APIs for Deleting/Resetting Memories to Support Chat Editing and Context Clearing](https://github.com/EverMind-AI/EverOS/issues/14) | feature request | closed |
| 167 | Fei-Craft/DS-Bot | [how about delete specific messages or selected portions of a group chat without deleting the entire group or its whole conversation.](https://github.com/Fei-Craft/DS-Bot/discussions/2355) | feature request | open |
| 168 | garrytan/gbrain | [Removal from an embedder's view: finishing a truncated derivation walk, purge_fact scope, and text kept on hidden derived rows](https://github.com/garrytan/gbrain/issues/10925) | feature request | closed |
| 169 | garrytan/gbrain | [Add remove_timeline_entry — timeline CRUD is add+read only](https://github.com/garrytan/gbrain/issues/2366) | feature request | closed |
| 170 | Gentleman-Programming/engram | [feat(cli): add engram delete command to remove observations](https://github.com/Gentleman-Programming/engram/issues/209) | feature request | closed |
| 171 | Gentleman-Programming/engram | [feat(store): no way to purge the version history of a live memory after redacting personal data](https://github.com/Gentleman-Programming/engram/issues/2425) | feature request | closed |
| 172 | Gentleman-Programming/engram | [Feature Request: Reset memories.](https://github.com/Gentleman-Programming/engram/issues/53) | feature request | closed |
| 173 | google/adk-go | [memory: no way to delete a memory entry (parity with adk-python delete_memory)](https://github.com/google/adk-go/issues/2804) | feature request | open |
| 174 | hindsightai/hindsight | [Feature request: per-memory delete endpoint (or tagged purge) for safe test-data cleanup](https://github.com/hindsightai/hindsight/issues/1414) | feature request | closed |
| 175 | hindsightai/hindsight | [A document's request history should go with the document (and a memory's with the memory)](https://github.com/hindsightai/hindsight/issues/6098) | feature request | closed |
| 176 | hindsightai/hindsight | [Bulk document delete as one server-side operation (by ids, id prefix, tags or metadata, with a dry run)](https://github.com/hindsightai/hindsight/issues/6979) | feature request | closed |
| 177 | kirodotdev/KiroCrew | [Bulk forget for memory facts, preferences and lessons from a file, with one confirmation](https://github.com/kirodotdev/KiroCrew/issues/42839) | feature request | closed |
| 178 | leepokai/Codync | [add long press delete to memories](https://github.com/leepokai/Codync/issues/546) | feature request | closed |
| 179 | letta-ai/letta-code | [feat: Add CLI command to delete conversations](https://github.com/letta-ai/letta-code/issues/1393) | feature request | closed |
| 180 | logancyang/obsidian-copilot | [Make local Agent session deletion truthful](https://github.com/logancyang/obsidian-copilot/issues/2888) | feature request | closed |
| 181 | mastra-ai/mastra | [Memory: an adapter-independent export/import surface (portability, data-subject requests, and the interop work starting upstream)](https://github.com/mastra-ai/mastra/issues/23740) | feature request | closed |
| 182 | melgarafael/DeskcommCRM | [LGPD: os dois caminhos de anonimizar ainda não alcançam 11 tabelas ligadas ao contato (acompanhamento do #1501)](https://github.com/melgarafael/DeskcommCRM/issues/1504) | feature request | closed |
| 183 | mem0ai/mem0 | [Add `disable_history` config to the open-source Python SDK/server (parity with JS `disableHistory`)](https://github.com/mem0ai/mem0/issues/6512) | feature request | open |
| 184 | MemTensor/MemOS | [feat: Expand deleteMemory API with Attribute-Based Bulk Deletion](https://github.com/MemTensor/MemOS/issues/930) | feature request | closed |
| 185 | microsoft/vscode | [Extension API to programmatically delete chat sessions](https://github.com/microsoft/vscode/issues/319722) | feature request | open |
| 186 | milind-soni/OpenMausBot | [Allow bots to forget or delete team (department) memory entries](https://github.com/milind-soni/OpenMausBot/issues/6669) | feature request | closed |
| 187 | Mintplex-Labs/anything-llm | [[FEAT]: Let users list and delete what the rag-memory agent tool stored](https://github.com/Mintplex-Labs/anything-llm/issues/7447) | feature request | closed |
| 188 | moorcheh-ai/memanto | [Add `memanto forget` delete a single memory](https://github.com/moorcheh-ai/memanto/issues/539) | feature request | closed |
| 189 | NateBJones-Projects/OB1 | [Add delete_thought, update_thought MCP tools and expose id in list/search responses](https://github.com/NateBJones-Projects/OB1/issues/113) | feature request | open |
| 190 | NateBJones-Projects/OB1 | [Feature request: Add delete_thought tool to core MCP server](https://github.com/NateBJones-Projects/OB1/issues/134) | feature request | closed |
| 191 | NateBJones-Projects/OB1 | [Add exposure to delete functions for ChatGPT](https://github.com/NateBJones-Projects/OB1/issues/523) | feature request | open |
| 192 | nearai/ironclaw | [[gateway] DELETE /api/memory — endpoint not yet implemented (blocks desktop client UX)](https://github.com/nearai/ironclaw/issues/4151) | feature request | open |
| 193 | nearai/ironclaw | [feat(memory): stable commit, feedback, and forget capabilities](https://github.com/nearai/ironclaw/issues/7948) | feature request | open |
| 194 | NevaMind-AI/memU | [Feature Request: Memory Deletion API & Multi-language Support for Cloud API](https://github.com/NevaMind-AI/memU/issues/342) | feature request | open |
| 195 | NevaMind-AI/memU | [Forget ability](https://github.com/NevaMind-AI/memU/issues/7) | feature request | closed |
| 196 | NousResearch/hermes-agent | [Feature: Memory Extraction (Atomic Facts from Text) + Forgetting (Decay, Pruning, Targeted Purge)](https://github.com/NousResearch/hermes-agent/issues/678) | feature request | open |
| 197 | open-webui/open-webui | [Ability to clear memories of all users](https://github.com/open-webui/open-webui/discussions/26286) | feature request | open |
| 198 | openai/codex | [Command for deleting conversation history](https://github.com/openai/codex/issues/13354) | feature request | closed |
| 199 | openclaw/openclaw | [Feature request: session-scoped reset / forget for chat and group contexts](https://github.com/openclaw/openclaw/issues/50790) | feature request | closed |
| 200 | OpenMinis/OpenMinis | [功能建议](https://github.com/OpenMinis/OpenMinis/issues/140) | feature request | open |
| 201 | RedPlanetHQ/core | [Add DELETE memory support in CORE](https://github.com/RedPlanetHQ/core/issues/11) | feature request | closed |
| 202 | rlaope/oh-my-hermes | [[Feature]: Add host-owned record, mutation, memory, and eval rails to llm-app-dev](https://github.com/rlaope/oh-my-hermes/issues/1373) | feature request | closed |
| 203 | semantica-agi/semantica | [[FEATURE] Erasure coordinator — purge_node() erases the graph but leaves the same content live in AgentMemory and the vector store](https://github.com/semantica-agi/semantica/issues/1018) | feature request | closed |
| 204 | semantica-agi/semantica | [ErasureCoordinator: FAISS, Milvus, and Weaviate vector backends have no delete capability erasure cannot be completed on them](https://github.com/semantica-agi/semantica/issues/1374) | feature request | closed |
| 205 | semantica-agi/semantica | [[FEATURE] Erasure receipt reports `complete` while derived data is still stored](https://github.com/semantica-agi/semantica/issues/2201) | feature request | open |
| 206 | semantica-agi/semantica | [[FEATURE] Retraction and purge for ContextGraph — no way to remove a node or edge without discarding the whole graph](https://github.com/semantica-agi/semantica/issues/955) | feature request | closed |
| 207 | stablyai/orca | [[Feature]: Option to isolate Orca sessions (especially orchestration workers) from native provider desktop app histories](https://github.com/stablyai/orca/issues/60341) | feature request | open |
| 208 | Tencent/WeKnora | [[Feature]: Long-term memory has no operator surface, so it cannot be used safely on channels where the subject has no account](https://github.com/Tencent/WeKnora/issues/3317) | feature request | open |
| 209 | TencentCloud/TencentDB-Agent-Memory | [[Feature] Add safe memory update and forget tools for natural-language requests](https://github.com/TencentCloud/TencentDB-Agent-Memory/issues/598) | feature request | closed |
| 210 | thedotmack/claude-mem | [Feature request: allow manual deletion/removal of specific entries](https://github.com/thedotmack/claude-mem/discussions/1293) | feature request | open |
| 211 | thedotmack/claude-mem | [[FEATURE] MCP `delete_observations_by_project(project)` tool/endpoint for bulk project wipe](https://github.com/thedotmack/claude-mem/issues/1962) | feature request | closed |
| 212 | thedotmack/claude-mem | [[FEATURE] `delete_observations` MCP tool + CLI + viewer trash icon (Issue #1292)](https://github.com/thedotmack/claude-mem/issues/1985) | feature request | closed |
| 213 | tinyhumansai/openhuman | [[cloud-storage] storage-facing endpoints: stop leaking local paths, purge backend on reset, gate desktop-only routes](https://github.com/tinyhumansai/openhuman/issues/7432) | feature request | closed |
| 214 | vercel/eve | [Sessions API: add sessions.delete() on eve/server and principal-scoped session erasure](https://github.com/vercel/eve/issues/7189) | feature request | open |
| 215 | vercel/eve | [Docs: data storage, retention, and residency guide (where each piece of data lives and what deletion covers)](https://github.com/vercel/eve/issues/7598) | feature request | closed |
| 216 | yc-software/qm | [Delete Google-derived data when a Google connection is revoked (Google Workspace AI Tools Addendum §2(b)(d))](https://github.com/yc-software/qm/issues/4464) | feature request | open |
| 217 | gastownhall/beads | [Is there a way to reset beads to the starting point?](https://github.com/gastownhall/beads/issues/479) | question | closed |
| 218 | hindsightai/hindsight | [Multi-agent shared memory: best practices for two agents collaborating on the same project?](https://github.com/hindsightai/hindsight/discussions/1576) | question | closed |
| 219 | hindsightai/hindsight | [Is there a way to delete a memory.](https://github.com/hindsightai/hindsight/discussions/3299) | question | closed |
| 220 | hindsightai/hindsight | [Question about memory correction and context retrieval in Hindsight](https://github.com/hindsightai/hindsight/discussions/7357) | question | open |
| 221 | makecindy/cindy | [Cloud Companion: backup retention and erasure on request for deleted memory files](https://github.com/makecindy/cindy/issues/13032) | question | closed |
| 222 | MemoriLabs/Memori | [[Bug] How to delete user memories?](https://github.com/MemoriLabs/Memori/issues/303) | question | open |
| 223 | Mintplex-Labs/anything-llm | [how can i reset Workspace chat memory by API?](https://github.com/Mintplex-Labs/anything-llm/issues/3444) | question | closed |
| 224 | Mirix-AI/MIRIX | [有没有删除记忆的功能](https://github.com/Mirix-AI/MIRIX/issues/111) | question | open |
| 225 | moltis-org/moltis | [How to forget a memory?](https://github.com/moltis-org/moltis/discussions/710) | question | closed |
| 226 | plastic-labs/honcho | [[Question] Production due diligence — EU data residency, retention/DPA, GDPR Art.17, ru-text scrubber, self-host](https://github.com/plastic-labs/honcho/issues/699) | question | closed |
| 227 | supermemoryai/supermemory | [Remove profile](https://github.com/supermemoryai/supermemory/issues/329) | question | closed |
| 228 | topoteretes/cognee | [Postgres locking after DELETE /api/v1/datasets](https://github.com/orgs/topoteretes/discussions/2262) | question | open |
| 229 | mem0ai/mem0 | [Memtru: reproducible checks for deleted agent memory returning after background work](https://github.com/mem0ai/mem0/discussions/7921) | other | open |
| 230 | microsoft/semantic-kernel | [Runnable memory deletion test for workflows with background updates](https://github.com/microsoft/semantic-kernel/discussions/15018) | other | open |
| 231 | open-jarvis/OpenJarvis | [Follow-ups from #579/#580 review: memory-service design alignment, test hygiene, uv.lock drift](https://github.com/open-jarvis/OpenJarvis/issues/582) | other | closed |
| 232 | Project-N-E-K-O/N.E.K.O | [串门清除接上 target_epochs（放开串门账号身份关联之前必须完成）](https://github.com/Project-N-E-K-O/N.E.K.O/issues/3405) | other | open |
| 233 | ruvnet/ruflo | [v3.6 Roadmap: Open Issues & ADR Tracking](https://github.com/ruvnet/ruflo/issues/1386) | other | open |
| 234 | topoteretes/cognee | [[Feature]:  Minimal tests from backup PR (relational helpers only)](https://github.com/topoteretes/cognee/issues/1969) | other | closed |
| 235 | topoteretes/cognee | [Telemetry insights: 2026-10-20 — Embedding-model guard also blocks the delete it recommends](https://github.com/topoteretes/cognee/issues/6084) | other | open |

## List 2: first-pass labels (111 posts)

| # | Repo | Title | Type | State |
|---|---|---|---|---|
| 1 | getzep/graphiti | [Orphaned entities not cleaned up during episode deletion due to missing MENTIONS relationships](https://github.com/getzep/graphiti/issues/1083) | real-use incident | open |
| 2 | getzep/graphiti | [resolve_extracted_edge's range guard discards a correctly-cited cross-list duplicate, leaking duplicate edges](https://github.com/getzep/graphiti/issues/1672) | real-use incident | closed |
| 3 | getzep/graphiti | [[BUG] MCP delete_episode has no group_id parameter — cannot delete from a non-default group on FalkorDB](https://github.com/getzep/graphiti/issues/1705) | real-use incident | closed |
| 4 | langchain-ai/langgraph | [`langgraph dev` (inmem runtime): deleting a thread leaks its channel blobs — unbounded memory growth in long-running dev servers](https://github.com/langchain-ai/langgraph/issues/8054) | real-use incident | closed |
| 5 | langchain-ai/langgraph | [In-memory runtime: runs left `running` by a dead process survive restart and permanently wedge their thread; `Threads.sweep_ttl` is a stub so `checkpointer.ttl` never frees anything](https://github.com/langchain-ai/langgraph/issues/9078) | real-use incident | closed |
| 6 | mem0ai/mem0 | [[OpenMemory] Lost all data when docker-compose down & up is used due to wrong volume path in docker-compose.yml](https://github.com/mem0ai/mem0/issues/2895) | real-use incident | closed |
| 7 | mem0ai/mem0 | [Memory deletion does not clean up Neo4j graph data](https://github.com/mem0ai/mem0/issues/3245) | real-use incident | closed |
| 8 | mem0ai/mem0 | [REST API `DELETE /memories?user_id=...` does not delete all matches in one call and returns misleading success message](https://github.com/mem0ai/mem0/issues/4957) | real-use incident | closed |
| 9 | mem0ai/mem0 | [[claude-code-plugin] `auto_search: false` is a dead setting — hook-driven searches ignore it and silently burn API quota](https://github.com/mem0ai/mem0/issues/6065) | real-use incident | open |
| 10 | mem0ai/mem0 | [PGVector: Memory.close() leaves the vector stores' connection pools open, so long-running hosts run out of Postgres connections](https://github.com/mem0ai/mem0/issues/7771) | real-use incident | open |
| 11 | topoteretes/cognee | [[Bug]: Re-ingesting deleted file fails due to PipelineRunAlreadyCompleted status](https://github.com/topoteretes/cognee/issues/2097) | real-use incident | closed |
| 12 | topoteretes/cognee | [[Bug]: forget() removes data/graph nodes but recall() can still surface deleted facts after re-cognify](https://github.com/topoteretes/cognee/issues/3526) | real-use incident | closed |
| 13 | topoteretes/cognee | [[Bug]: remember() into a previously forget()-ed dataset name always fails with 409 RetryError[ProgrammingError] (full deletion tombstones the name; memory_only=True does not)](https://github.com/topoteretes/cognee/issues/3895) | real-use incident | closed |
| 14 | topoteretes/cognee | [[Bug]: prune_system(vector=True) drops the entire relational schema on PGVector — metadata=False offers no protection](https://github.com/topoteretes/cognee/issues/4956) | real-use incident | closed |
| 15 | topoteretes/cognee | [Telemetry insights: 2026-10-20 — Embedding-model guard also blocks the delete it recommends](https://github.com/topoteretes/cognee/issues/6084) | real-use incident | open |
| 16 | topoteretes/cognee | [[Bug]: Embedding-model guard (ensure_embedding_model_matches) blocks DELETE and forget() operations on mismatched datasets](https://github.com/topoteretes/cognee/issues/6092) | real-use incident | open |
| 17 | topoteretes/cognee | [[Bug]: Deleting a dataset with a live agent session: the next sync recreates it under the agent key and the session can't switch away](https://github.com/topoteretes/cognee/issues/6557) | real-use incident | open |
| 18 | topoteretes/cognee | [Recreated dataset reuses its deterministic ID but loses all non-owner ACLs, silently locking out shared principals](https://github.com/topoteretes/cognee/issues/6558) | real-use incident | closed |
| 19 | crewAIInc/crewAI | [Memory.forget() races pending background saves from remember_many(): forgotten content is resurrected after drain_writes()](https://github.com/crewAIInc/crewAI/issues/7290) | incident | closed |
| 20 | crewAIInc/crewAI | [[BUG] Memory scope paths are not anchored: "sales" and "/sales" select different records](https://github.com/crewAIInc/crewAI/issues/8255) | incident | closed |
| 21 | crewAIInc/crewAI | [[BUG] Failed LanceDB memory updates delete the original record](https://github.com/crewAIInc/crewAI/issues/8302) | incident | closed |
| 22 | crewAIInc/crewAI | [[BUG] Memory-enabled checkpoints fail because RecallFlow redeclares initial_state without the base Flow serializer](https://github.com/crewAIInc/crewAI/issues/8318) | incident | closed |
| 23 | crewAIInc/crewAI | [[BUG] LanceDBStorage.delete(scope_prefix=...) also deletes all root-scope ('/') memories — scoped forget silently destroys unrelated records](https://github.com/crewAIInc/crewAI/issues/8404) | incident | closed |
| 24 | crewAIInc/crewAI | [LanceDBStorage.delete(scope_prefix=...) deletes all root-scope records and leaks sibling scopes](https://github.com/crewAIInc/crewAI/issues/8558) | incident | closed |
| 25 | crewAIInc/crewAI | [LanceDBStorage.delete() ignores record_ids intersection with older_than and category/metadata filters](https://github.com/crewAIInc/crewAI/issues/8563) | incident | closed |
| 26 | crewAIInc/crewAI | [LanceDBStorage.reset(scope_prefix=...) also deletes sibling scopes that sort below '/'](https://github.com/crewAIInc/crewAI/issues/8655) | incident | closed |
| 27 | crewAIInc/crewAI | [Consolidation silently drops private and source, turning a private memory public](https://github.com/crewAIInc/crewAI/issues/8659) | incident | closed |
| 28 | crewAIInc/crewAI | [[BUG] LanceDB delete(scope_prefix=X) also deletes every record in root scope '/'; text-prefix filter leaks sibling scopes](https://github.com/crewAIInc/crewAI/issues/8867) | incident | closed |
| 29 | crewAIInc/crewAI | [[BUG] A flow with a custom `FlowPersistence` cannot be restored from a checkpoint: "Can't instantiate abstract class FlowPersistence"](https://github.com/crewAIInc/crewAI/issues/8971) | incident | open |
| 30 | getzep/graphiti | [build_communities(group_ids=...) wipes ALL communities, then rebuilds only the selected groups](https://github.com/getzep/graphiti/issues/1657) | incident | closed |
| 31 | getzep/graphiti | [[BUG] remove_episode deletes a fact that another episode still supports](https://github.com/getzep/graphiti/issues/2024) | incident | closed |
| 32 | getzep/graphiti | [[BUG] add_episode_bulk does not set entity_edges on episodes](https://github.com/getzep/graphiti/issues/2027) | incident | closed |
| 33 | getzep/graphiti | [[Bug] remove_episode deletes restated facts and leaves a removed episode's content in summaries and invalidations](https://github.com/getzep/graphiti/issues/2034) | incident | closed |
| 34 | getzep/graphiti | [[Bug] build_communities(group_ids=[]) deletes all communities and builds none](https://github.com/getzep/graphiti/issues/2217) | incident | closed |
| 35 | getzep/graphiti | [FalkorDB: add_triplet writes to the default graph and clear_data(group_ids) deletes nothing](https://github.com/getzep/graphiti/issues/2297) | incident | closed |
| 36 | getzep/graphiti | [[BUG] clear_graph MCP tool fails silently due to async session context manager bug in clear_data function](https://github.com/getzep/graphiti/issues/848) | incident | open |
| 37 | langchain-ai/langgraph | [pregel: Command(goto=...) and Command(goto=Send(...)) silently bypass interrupt_before on existing threads](https://github.com/langchain-ai/langgraph/issues/10175) | incident | open |
| 38 | langchain-ai/langgraph | [How do I delete a namespace in long-term memory?](https://github.com/langchain-ai/langgraph/issues/3917) | incident | closed |
| 39 | langchain-ai/langgraph | [Nested subgraph with own checkpointer has writes stored under wrong namespace (regression in 1.2.3)](https://github.com/langchain-ai/langgraph/issues/8038) | incident | closed |
| 40 | langchain-ai/langgraph | [Regression in 1.1.7 (#7498): time travel to a subgraph checkpoint reruns the whole subgraph from __start__](https://github.com/langchain-ai/langgraph/issues/8458) | incident | closed |
| 41 | langchain-ai/langgraph | [checkpoint-sqlite: TTL sweepers outlive `from_conn_string` contexts](https://github.com/langchain-ai/langgraph/issues/8589) | incident | closed |
| 42 | langchain-ai/langgraph | [SqliteStore: deleted items leave their embeddings in store_vectors (ON DELETE CASCADE never fires)](https://github.com/langchain-ai/langgraph/issues/8757) | incident | open |
| 43 | langchain-ai/langgraph | [error_handler is executed again on resume even if it already ran and commited its write](https://github.com/langchain-ai/langgraph/issues/9002) | incident | open |
| 44 | langchain-ai/langgraph | [RedisCache.clear treats literal namespace characters as Redis wildcards](https://github.com/langchain-ai/langgraph/issues/9104) | incident | open |
| 45 | langchain-ai/langgraph | [Resuming one of two parallel interrupts inside a subgraph re-runs a sibling node that already completed](https://github.com/langchain-ai/langgraph/issues/9106) | incident | closed |
| 46 | langchain-ai/langgraph | [langgraph-checkpoint-sqlite: delete_thread() and SqliteStore.delete() leave the deleted text and embeddings in the database files](https://github.com/langchain-ai/langgraph/issues/9362) | incident | open |
| 47 | langchain-ai/langmem | [What LangMem leaves after a deletion — results, and two things you may want to know](https://github.com/langchain-ai/langmem/issues/202) | incident | open |
| 48 | langchain-ai/langmem | [LocalReflectionExecutor.shutdown(cancel_futures=True) skips queued tasks submitted with thread_id=None](https://github.com/langchain-ai/langmem/issues/210) | incident | open |
| 49 | langchain-ai/langmem | [manage_memory update re-creates a deleted memory (and creates one for any unknown id)](https://github.com/langchain-ai/langmem/issues/217) | incident | open |
| 50 | letta-ai/letta | [GitEnabledBlockManager.sync_blocks_from_git is additive-only — deleted/moved files leave orphaned blocks in postgres](https://github.com/letta-ai/letta/issues/3323) | incident | closed |
| 51 | mem0ai/mem0 | [memory.reset() do not clean graph database](https://github.com/mem0ai/mem0/issues/3040) | incident | closed |
| 52 | mem0ai/mem0 | [delete_all not working.](https://github.com/mem0ai/mem0/issues/3695) | incident | closed |
| 53 | mem0ai/mem0 | [Bug: memories table was dropped by this reset call](https://github.com/mem0ai/mem0/issues/3785) | incident | closed |
| 54 | mem0ai/mem0 | [When using FAISS vector db the delete function will not delete the vector from the FAISS index](https://github.com/mem0ai/mem0/issues/3787) | incident | closed |
| 55 | mem0ai/mem0 | [`delete_all()` incorrectly calls `reset()`, deleting memories of all users instead of filtered ones](https://github.com/mem0ai/mem0/issues/3928) | incident | closed |
| 56 | mem0ai/mem0 | [Data Loss in `_process_metadata_filters` with `AND` operator](https://github.com/mem0ai/mem0/issues/4850) | incident | closed |
| 57 | mem0ai/mem0 | [delete/update can skip entity cleanup in fresh Python SDK processes](https://github.com/mem0ai/mem0/issues/4863) | incident | open |
| 58 | mem0ai/mem0 | [`delete_all()` only removes the first page of memories when more than the vector store limit exists](https://github.com/mem0ai/mem0/issues/4869) | incident | closed |
| 59 | mem0ai/mem0 | [delete api doesn't work](https://github.com/mem0ai/mem0/issues/5066) | incident | closed |
| 60 | mem0ai/mem0 | [bug: reset() only drops history table, leaving stale messages](https://github.com/mem0ai/mem0/issues/5578) | incident | closed |
| 61 | mem0ai/mem0 | [bug: AsyncMemory.reset() does not reset entity store](https://github.com/mem0ai/mem0/issues/5582) | incident | closed |
| 62 | mem0ai/mem0 | [bug(chroma): delete() passes scalar string to ids parameter, silently deletes nothing](https://github.com/mem0ai/mem0/issues/5698) | incident | closed |
| 63 | mem0ai/mem0 | [bug(milvus): delete() passes scalar ID instead of list, crashes or silently fails](https://github.com/mem0ai/mem0/issues/5699) | incident | closed |
| 64 | mem0ai/mem0 | [bug(oss): delete_all() skips entity ID validation, causing silent no-op deletes](https://github.com/mem0ai/mem0/issues/5734) | incident | closed |
| 65 | mem0ai/mem0 | [bug(opensearch): list() without top_k silently caps at 10 results, truncating get_all()/delete_all()](https://github.com/mem0ai/mem0/issues/6108) | incident | closed |
| 66 | mem0ai/mem0 | [pi-agent-plugin: memories added under scope="global" are permanently unreachable by search/get_all](https://github.com/mem0ai/mem0/issues/6168) | incident | open |
| 67 | mem0ai/mem0 | [Pinecone reset()/delete_col() ignore namespace — wipes entire shared index, destroying other tenants' data](https://github.com/mem0ai/mem0/issues/6279) | incident | closed |
| 68 | mem0ai/mem0 | [bug(vector-stores): Memory.reset() silently keeps all memories on local Qdrant (the default store)](https://github.com/mem0ai/mem0/issues/6411) | incident | closed |
| 69 | mem0ai/mem0 | [Elasticsearch `list()` silently caps at 10 results, truncating delete_all/get_all](https://github.com/mem0ai/mem0/issues/6416) | incident | open |
| 70 | mem0ai/mem0 | [OpenSearch `list()` silently caps at 10 results, truncating delete_all/get_all](https://github.com/mem0ai/mem0/issues/6417) | incident | closed |
| 71 | mem0ai/mem0 | [`delete_all()` silently deletes only the first 100 memories](https://github.com/mem0ai/mem0/issues/6627) | incident | closed |
| 72 | mem0ai/mem0 | [bug(vector_stores/cassandra): list() applies top_k before the client-side filters, returning a fraction of matching vectors](https://github.com/mem0ai/mem0/issues/6867) | incident | open |
| 73 | mem0ai/mem0 | [Flush Valkey documents on collection reset](https://github.com/mem0ai/mem0/issues/6995) | incident | open |
| 74 | mem0ai/mem0 | [Entity-index cleanup is skipped in any process that has not written entities, so deletions leave permanent stale links](https://github.com/mem0ai/mem0/issues/7226) | incident | open |
| 75 | mem0ai/mem0 | [bug(memory): delete_all() leaves the scope's session messages, which are re-sent to the LLM on the next add()](https://github.com/mem0ai/mem0/issues/7452) | incident | open |
| 76 | mem0ai/mem0 | [CLI project-wide deletion ignores --dry-run and issues a DELETE request](https://github.com/mem0ai/mem0/issues/7588) | incident | open |
| 77 | mem0ai/mem0 | [LangChain-backed Chroma rejects compound entity filters: get_all returns empty and AsyncMemory.delete_all reports success without deleting](https://github.com/mem0ai/mem0/issues/7670) | incident | open |
| 78 | mem0ai/mem0 | [TS SDK / Qdrant: entity cleanup only reads the first 10k entity rows](https://github.com/mem0ai/mem0/issues/7763) | incident | open |
| 79 | mem0ai/mem0 | [update() re-creates a record deleted mid-flight in 6 upsert-style vector stores (milvus, baidu, cassandra, s3_vectors, turbopuffer, langchain)](https://github.com/mem0ai/mem0/issues/7807) | incident | open |
| 80 | mem0ai/mem0 | [bug(cli): saving an API key replaces a symlinked ~/.zshrc / ~/.bashrc / ~/.claude/settings.json with a regular file](https://github.com/mem0ai/mem0/issues/7943) | incident | open |
| 81 | mem0ai/mem0 | [[Bug]: Self-hosted make clean leaves host ./history/history.db intact despite "Wipe all data", and Dashboard "permanently removed" retains readable old_memory in SQLite history](https://github.com/mem0ai/mem0/issues/8076) | incident | open |
| 82 | mem0ai/mem0 | [[Bug]: Claude Code plugin flush_worker.py skips paused check before uploading, and forget_local_repo leaves pending/*.json handoff files on disk](https://github.com/mem0ai/mem0/issues/8077) | incident | open |
| 83 | mem0ai/mem0 | [TypeScript deleteUsers() only deletes the first entity page while reporting all entities deleted](https://github.com/mem0ai/mem0/issues/8186) | incident | open |
| 84 | mem0ai/mem0 | [TypeScript OSS: Memory.reset() discards vector stores without closing their PostgreSQL clients](https://github.com/mem0ai/mem0/issues/8332) | incident | closed |
| 85 | topoteretes/cognee | [Possible Issue with Graph Node Deletions](https://github.com/topoteretes/cognee/issues/1204) | incident | closed |
| 86 | topoteretes/cognee | [Shared data: deleting from one dataset wipes the same data from other datasets that share it](https://github.com/topoteretes/cognee/issues/2732) | incident | closed |
| 87 | topoteretes/cognee | [[Bug]: Neo4jAdapter missing close() method causes connection pool leak when evicted from closing_lru_cache](https://github.com/topoteretes/cognee/issues/3193) | incident | closed |
| 88 | topoteretes/cognee | [[Bug]: Cloud sync never prunes deleted files because _prune_cloud_dataset() is never invoked](https://github.com/topoteretes/cognee/issues/3506) | incident | closed |
| 89 | topoteretes/cognee | [bug(neo4j): has_edges never matches (internal id() vs id property) and returns booleans; get_connections drops all edge properties](https://github.com/topoteretes/cognee/issues/4187) | incident | closed |
| 90 | topoteretes/cognee | [[Bug]: File-storage health check can delete an existing object](https://github.com/topoteretes/cognee/issues/4329) | incident | closed |
| 91 | topoteretes/cognee | [[Bug]:  Confluence connector skips entity extraction and stops syncing edits/deletions on current cognee](https://github.com/topoteretes/cognee/issues/5564) | incident | open |
| 92 | topoteretes/cognee | [Document full-snapshot sources: reconcile verified empty snapshots after final deletion](https://github.com/topoteretes/cognee/issues/5576) | incident | open |
| 93 | topoteretes/cognee | [[Bug]: Google Drive sync deletes edited "My Drive" files from memory (root alias never matches parents)](https://github.com/topoteretes/cognee/issues/5639) | incident | open |
| 94 | topoteretes/cognee | [[Bug]: remove_disconnected_chunks looks up edges the graph no longer writes, then deletes unrelated nodes](https://github.com/topoteretes/cognee/issues/5686) | incident | closed |
| 95 | topoteretes/cognee | [[Bug]: DLT orphan cleanup re-resolves the dataset by name, deleting the caller's own data when writing to a shared dataset by id](https://github.com/topoteretes/cognee/issues/5983) | incident | closed |
| 96 | topoteretes/cognee | [[Bug]: Google Drive connector misses files inside a subfolder that is moved into or out of the synced folder](https://github.com/topoteretes/cognee/issues/6245) | incident | open |
| 97 | topoteretes/cognee | [[Bug]: Google Drive source keeps the files of a folder moved out of the synced folder](https://github.com/topoteretes/cognee/issues/6285) | incident | open |
| 98 | topoteretes/cognee | [[Bug]: drop_dlt_dataset leaves the dlt pipeline directory on Windows when state.json contains non-ASCII text](https://github.com/topoteretes/cognee/issues/6813) | incident | open |
| 99 | topoteretes/cognee | [[Bug]: Notion connector forgets live pages when a listing returns 200 without results](https://github.com/topoteretes/cognee/issues/6818) | incident | open |
| 100 | topoteretes/cognee | [[Bug]: Deleting documents leaves FactConflict nodes that nothing supports](https://github.com/topoteretes/cognee/issues/6904) | incident | open |
| 101 | getzep/graphiti | [[Feature] remove_episode: undo the invalidations made by the removed episode](https://github.com/getzep/graphiti/issues/2165) | feature request | open |
| 102 | getzep/graphiti | [How to forget knowledge?](https://github.com/getzep/graphiti/issues/864) | feature request | closed |
| 103 | letta-ai/letta | [Feature Request: Multi-Select and Bulk Delete for Archival Memory](https://github.com/letta-ai/letta/issues/2589) | feature request | closed |
| 104 | letta-ai/letta | [Deleting Agent Deletes All Agent block entries (already deletes all blocks_agents entries)](https://github.com/letta-ai/letta/issues/2631) | feature request | closed |
| 105 | letta-ai/letta | [Add conversation deletion (soft delete)](https://github.com/letta-ai/letta/issues/3170) | feature request | closed |
| 106 | letta-ai/letta | [Ezra support agent: periodically purge /user block info](https://github.com/letta-ai/letta/issues/3175) | feature request | closed |
| 107 | topoteretes/cognee | [[Feature]:  Minimal tests from backup PR (relational helpers only)](https://github.com/topoteretes/cognee/issues/1969) | feature request | closed |
| 108 | topoteretes/cognee | [Skills API has no delete/upsert — re-ingesting a skill creates a duplicate node with no API path to remove it](https://github.com/topoteretes/cognee/issues/4280) | feature request | closed |
| 109 | topoteretes/cognee | [No supported way to detect or clean up graph/vector artifacts whose Data row is gone (cross-store drift); vector-only rows unreachable by any delete](https://github.com/topoteretes/cognee/issues/6937) | feature request | open |
| 110 | topoteretes/cognee | [Researching cognee - how do doc IDs work?](https://github.com/orgs/topoteretes/discussions/1867) | question | open |
| 111 | mem0ai/mem0 | [[Reference Implementation] Memory lifecycle management for local Mem0 deployments — Ebbinghaus decay + auto-cleanup](https://github.com/mem0ai/mem0/discussions/5393) | other | open |
