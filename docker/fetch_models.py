"""Download the local models at pinned revisions and point refs/main at them, so code that loads a model by
name only (e.g. graphiti's BGERerankerClient) gets exactly the pinned revision when offline."""
import os
from pathlib import Path

from huggingface_hub import snapshot_download

MODELS = {
    "BAAI/bge-small-en-v1.5": "5c38ec7c405ec4b44b94cc5a9bb96e735b38267a",
    "BAAI/bge-reranker-v2-m3": "953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e",
}
# fastembed's BM25 model (Mem0 hybrid search, best-practice config), stored in fastembed's own cache
FASTEMBED = {"Qdrant/bm25": "22b8d2af71a76161e18dd432d2cee0eefa66e412"}


def fetch(repo: str, sha: str, cache: Path) -> None:
    snapshot_download(repo, revision=sha, cache_dir=str(cache))
    ref = cache / f"models--{repo.replace('/', '--')}" / "refs" / "main"
    ref.parent.mkdir(parents=True, exist_ok=True)
    ref.write_text(sha)
    print(repo, sha)


for repo, sha in MODELS.items():
    fetch(repo, sha, Path(os.environ["HF_HOME"]) / "hub")
for repo, sha in FASTEMBED.items():
    fetch(repo, sha, Path(os.environ["FASTEMBED_CACHE_PATH"]))
