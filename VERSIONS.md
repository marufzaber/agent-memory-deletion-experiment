# Pinned versions

| Component | Version | Pin |
|---|---|---|
| Python base image | python:3.12-slim | `python@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016` |
| Qdrant | v1.20.4 | `qdrant/qdrant@sha256:82ffd84c4e2fff9634e7d2ef1e48c17f397585e0f96e6d90362b95c89d8e6439` |
| Neo4j | 5.26.35-community | `neo4j@sha256:11840c0d05d796e092205eea604aec64d447e3f259fb7bde105d0adc14c8dd4f` |
| Postgres + pgvector (LangMem store, E2-E5) | 17 / pgvector 0.8.7 | `pgvector/pgvector:0.8.7-pg17@sha256:b513c48566e4777cd3370451400000c78eda6a08131d68f4c31d4a76f27bd8fd` |
| Letta Code (Letta; local backend + MemFS, E2-E5) | 0.34.103 (node 22.23.4) | `letta/letta@sha256:069fe7ab1624512341b6460e42a45772c08f62708ca18996e87004c81bfad572`; node and the letta-code package are copied from this image into the harness image |
| langmem / langgraph / langgraph-checkpoint-postgres | 0.0.30 / 1.3.4 / 3.3.0 | requirements.txt |
| langchain-anthropic / psycopg / psycopg-pool / orjson | 1.9.1 / 3.3.10 / 3.3.4 / 3.13.0 | requirements.txt (orjson: imported by langmem, not declared) |
| git (file memory best practice) | 2.47.3 (Debian trixie) | Dockerfile apt |
| mem0ai | 2.2.1 | requirements.txt |
| graphiti-core[anthropic,sentence-transformers] | 0.32.1 | requirements.txt |
| anthropic SDK | 2.22.0 | requirements.txt |
| qdrant-client / neo4j driver | 1.20.1 / 6.4.1 | requirements.txt |
| torch (CPU) / sentence-transformers / transformers | 2.15.0 / 6.3.0 / 5.27.1 | Dockerfile, requirements.txt |
| spaCy / en_core_web_sm (Mem0 BM25 + entities) | 3.8.21 / 3.8.0 | requirements.txt |
| fastembed (Mem0 BM25, best practice) | 0.10.0 | requirements.txt |
| BM25 model | Qdrant/bm25 | HF revision `22b8d2af71a76161e18dd432d2cee0eefa66e412` |
| Embedder | BAAI/bge-small-en-v1.5 | HF revision `5c38ec7c405ec4b44b94cc5a9bb96e735b38267a` |
| Reranker | BAAI/bge-reranker-v2-m3 | HF revision `953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e` |
| Models | claude-haiku-5-5, claude-sonnet-5-5, claude-opus-5-5 | config/base.yaml `llm.roles` |
| Claude Code CLI (subscription roles: conversation generator, trace judge) | 2.1.332 at harness build time | recorded per call (version and serving model) in `data/runs/<exp>/<run>/manifest.json` and in each call-log record (`cli`) |

The full resolved package list is written to `/opt/requirements.lock` in the image
(`docker compose run --rm harness cat /opt/requirements.lock`); a copy is committed as requirements.lock.
