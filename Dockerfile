# E1 harness image: Python 3.12, CPU-only torch, pinned libraries, local embedding/reranker models baked in.
# Letta Code (the current Letta; its memory is git-backed MemFS), pinned by image digest; only node and the
# letta-code package are copied out of it, nothing is installed from npm.
FROM letta/letta@sha256:069fe7ab1624512341b6460e42a45772c08f62708ca18996e87004c81bfad572 AS letta

FROM python@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
ENV PIP_NO_CACHE_DIR=1 PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    HF_HOME=/opt/hf FASTEMBED_CACHE_PATH=/opt/fastembed MEM0_TELEMETRY=False GRAPHITI_TELEMETRY_ENABLED=false EMBEDDING_DIM=384 \
    MEM0_DIR=/tmp/mem0
# git: file memory's best-practice config keeps MEMORY.md in a git repository (E4/E5)
RUN apt-get update && apt-get install -y --no-install-recommends git && rm -rf /var/lib/apt/lists/* && git --version
RUN pip install torch==2.15.0 --index-url https://download.pytorch.org/whl/cpu
# Local models, pinned by Hugging Face revision; runtime is offline (HF_HUB_OFFLINE=1).
RUN pip install huggingface_hub==2.7.0
COPY docker/fetch_models.py /tmp/fetch_models.py
RUN python /tmp/fetch_models.py
COPY requirements.txt /tmp/requirements.txt
RUN pip install -r /tmp/requirements.txt && pip freeze > /opt/requirements.lock
ENV HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
# fail the build if the pinned BM25 model does not load offline
RUN python -c "from fastembed import SparseTextEmbedding as S; print(len(list(S('Qdrant/bm25', cache_dir='/opt/fastembed', local_files_only=True).embed(['dock address']))[0].indices))"
COPY --from=letta /usr/local/bin/node /usr/local/bin/node
COPY --from=letta /usr/local/lib/node_modules/@letta-ai/letta-code /usr/local/lib/node_modules/@letta-ai/letta-code
RUN ln -s ../lib/node_modules/@letta-ai/letta-code/dist/letta.js /usr/local/bin/letta && letta --version
WORKDIR /app
