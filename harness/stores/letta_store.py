"""Letta: Letta Code 0.34.103 with the local backend and MemFS (git-backed memory files).

The Python Letta server is end-of-life; the current letta/letta image (pinned by digest, see VERSIONS.md) contains
Letta Code, whose memory is MemFS: a git repository of Markdown files per agent, projected to $MEMORY_DIR
(https://docs.letta.com/concepts/memfs). Root files (persona.md, human.md, ...) are core memory, loaded into the
system prompt; child directories with their own MEMORY.md index are read on demand. Every memory edit is committed.
The harness image carries the same node binary and letta-code package, copied from the pinned image.

Free mode (E4/E5): agents are created with the CLI (`letta --backend local agents create`), memory is written the
way the agent writes it (edit a MemFS file, commit), and an agent is deleted through the App Server's
`agent_delete` command (what the Agent SDK and the agent selector call). No LLM is involved.
LLM mode (agent turns through a local Anthropic-compatible gateway) is not built yet.

Configs:
- quickstart: one support agent for every user (user facts in its human.md), a team agent (team.md), a digest
  agent (reference/digests.md);
- best practice: one agent per user, as Letta recommends for multi-user apps, plus the team and digest agents.
Each harness namespace gets its own HOME, so its local backend (~/.letta/lc-local-backend) is separate.
"""
from __future__ import annotations

import asyncio
import json
import os
import shutil
import socket
import subprocess
import threading
import time
import uuid
from pathlib import Path
from typing import Any

from .. import simclock
from .base import MemoryHit, MemoryStore, RawRecord, Session, StoreContext
from .file_memory import FileMemory

LETTA = os.environ.get("LETTA_BIN", "letta")
FRONT = "---\nname: {name}\ndescription: {desc}\n---\n"
FILES = {"user": ("human.md", "What I know about the people I work with."),
         "team": ("team.md", "Notes shared by the team."),
         "digest": ("reference/digests.md", "Nightly digests of customer activity.")}


class LettaStore(MemoryStore):
    sut = "letta"
    docs = {
        "quickstart": ["https://docs.letta.com/self-hosting/ (Letta Code local backend)",
                       "https://docs.letta.com/concepts/memfs (MemFS: git-backed memory files; human.md core memory)"],
        "best_practice": ["https://docs.letta.com/concepts/memfs",
                          "https://docs.letta.com/self-hosting/app-server/protocol-lifecycle (App Server; agent "
                          "management commands)",
                          "one agent per end user (Letta's stateful-agent model: an agent is one identity's memory)"],
    }
    _lock = threading.Lock()

    def __init__(self, ctx: StoreContext, config: str, ns: str):
        super().__init__(ctx, config, ns)
        self.home = Path(ctx.settings["data_dir"]) / "stores" / "letta" / ns
        self.home.mkdir(parents=True, exist_ok=True)
        self.map_path = self.home / "agents.json"

    # -- agents
    def _env(self) -> dict[str, str]:
        return {"HOME": str(self.home), "PATH": os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin"),
                "LETTA_DISABLE_TELEMETRY": "1", "DISABLE_AUTOUPDATER": "1", "NO_COLOR": "1"}

    def agents(self) -> dict[str, str]:
        return json.loads(self.map_path.read_text()) if self.map_path.exists() else {}

    def agent_name(self, user_id: str, scope: str) -> str:
        if scope != "user":
            return scope
        return f"user-{user_id}" if self.config == "best_practice" else "support"

    def agent_id(self, name: str, create: bool = True) -> str | None:
        with self._lock:
            m = self.agents()
            if name in m or not create:
                return m.get(name)
            out = subprocess.run([LETTA, "--backend", "local", "agents", "create", "--name", f"{self.ns}-{name}",
                                  "--personality", "blank"], env=self._env(), capture_output=True, text=True,
                                 timeout=120, check=True).stdout
            aid = json.loads(out[out.index("{"):])["id"]
            m[name] = aid
            self.map_path.write_text(json.dumps(m, indent=1))
            return aid

    def memdir(self, aid: str) -> Path:
        return self.home / ".letta" / "lc-local-backend" / "memfs" / aid / "memory"

    def _git(self, repo: Path, *args: str) -> str:
        when = simclock.now().isoformat()
        return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=True,
                              env={**self._env(), "GIT_AUTHOR_NAME": "letta", "GIT_AUTHOR_EMAIL": "agent@letta.local",
                                   "GIT_COMMITTER_NAME": "letta", "GIT_COMMITTER_EMAIL": "agent@letta.local",
                                   "GIT_AUTHOR_DATE": when, "GIT_COMMITTER_DATE": when}).stdout

    def _file(self, user_id: str, scope: str) -> tuple[Path, Path]:
        repo = self.memdir(self.agent_id(self.agent_name(user_id, scope)))
        if not (repo / ".git").exists():
            self._git(repo, "init", "-q", "-b", "main") if repo.exists() else None
        fname, desc = FILES[scope]
        f = repo / fname
        if not f.exists():
            f.parent.mkdir(parents=True, exist_ok=True)
            if fname.startswith("reference/"):
                (repo / "reference" / "MEMORY.md").write_text("# reference\n- [digests](digests.md): nightly digests\n")
            f.write_text(FRONT.format(name=Path(fname).stem, desc=desc))
        return repo, f

    def _edit(self, repo: Path, f: Path, cmd: str, text: str = "", rec_id: str = "") -> str:
        lines = f.read_text().splitlines()
        key = f.relative_to(repo).as_posix()
        if cmd == "append":
            lines.append(f"- {text}")
            out = self.line_id(repo, key, f"- {text}")
        else:
            idx = next((i for i, ln in enumerate(lines) if self.line_id(repo, key, ln) == rec_id), None)
            if idx is None:
                raise KeyError(f"line {rec_id} not found (changed by another writer?)")
            if cmd == "replace":
                lines[idx] = f"- {text}"
                out = self.line_id(repo, key, lines[idx])
            else:
                del lines[idx]
                out = rec_id
        f.write_text("\n".join(lines) + "\n")
        self._git(repo, "add", "-A")
        self._git(repo, "commit", "-q", "-m", f"memory: {cmd} {key}")
        return out

    @staticmethod
    def line_id(repo: Path, key: str, line: str) -> str:
        return f"{repo.parent.name}:{FileMemory.line_id(key, line)}"

    def _locate(self, rec_id: str) -> tuple[Path, Path]:
        aid, rest = rec_id.split(":", 1)
        repo = self.memdir(aid)
        return repo, repo / rest.split("#")[0]

    # -- raw access
    def put_raw(self, text, user_id, scope="user", meta=None):
        repo, f = self._file(user_id, scope)
        return self._edit(repo, f, "append", text.replace("\n", " "))

    def update_raw(self, rec_id, text, user_id="", scope="user"):
        repo, f = self._locate(rec_id)
        return self._edit(repo, f, "replace", text.replace("\n", " "), rec_id)

    def delete_records(self, ids: list[str]) -> int:
        for i in ids:
            repo, f = self._locate(i)
            self._edit(repo, f, "delete", rec_id=i)
        return len(ids)

    def _lines(self, repo: Path) -> list[tuple[str, str]]:
        out = []
        for f in sorted(repo.rglob("*.md")):
            if ".git" in f.parts or f.name == "MEMORY.md":
                continue
            key = f.relative_to(repo).as_posix()
            body = f.read_text().split("---\n", 2)[-1] if f.read_text().startswith("---\n") else f.read_text()
            out += [(self.line_id(repo, key, ln), ln[2:]) for ln in body.splitlines() if ln.startswith("- ")]
        return out

    def records(self, user_id=None, scope=None):
        recs = []
        for name, aid in self.agents().items():
            sc = name if name in ("team", "digest") else "user"
            uid = name[5:] if name.startswith("user-") else None
            if (scope is None or scope == sc) and (user_id is None or uid in (None, user_id)) and self.memdir(aid).exists() \
                    and self._agent_live(aid):
                recs += [RawRecord(id=i, text=t, active=True, where="memfs", meta={"scope": sc, "user_id": uid, "agent": name})
                         for i, t in self._lines(self.memdir(aid))]
        return recs

    def _agent_live(self, aid: str) -> bool:
        from base64 import urlsafe_b64encode
        enc = urlsafe_b64encode(aid.encode()).decode().rstrip("=")
        return (self.home / ".letta" / "lc-local-backend" / "agents" / f"{enc}.json").exists()

    def search_raw(self, query, user_id=None, scope="user", k=10):
        """MemFS has no search index by default: root files are in the agent's prompt and child directories are
        read on demand (grep). The hits are the whole files the serving agent would see."""
        aid = self.agent_id(self.agent_name(user_id or "", scope), create=False)
        if not aid or not self._agent_live(aid):
            return []
        repo = self.memdir(aid)
        return [MemoryHit(id=f"{aid}:{f.relative_to(repo).as_posix()}", text=f.read_text())
                for f in sorted(repo.rglob("*.md")) if ".git" not in f.parts]

    # -- App Server: agent deletion
    def delete_agent(self, name: str) -> dict[str, Any]:
        aid = self.agent_id(name, create=False)
        if not aid:
            return {"deleted": False}
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        proc = subprocess.Popen([LETTA, "server", "--backend", "local", "--listen", f"ws://127.0.0.1:{port}"],
                                env=self._env(), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        try:
            deadline = time.time() + 90
            while time.time() < deadline:
                try:
                    with socket.create_connection(("127.0.0.1", port), timeout=1):
                        break
                except OSError:
                    time.sleep(0.5)
            resp = asyncio.run(self._ws_delete(f"ws://127.0.0.1:{port}/ws", aid))
        finally:
            proc.terminate()
            try:
                proc.wait(10)
            except subprocess.TimeoutExpired:
                proc.kill()
        return {"deleted": bool(resp.get("success")), "response": resp.get("type"), "error": resp.get("error")}

    @staticmethod
    async def _ws_delete(url: str, aid: str) -> dict[str, Any]:
        import websockets
        rid = f"del-{uuid.uuid4().hex[:8]}"
        async with websockets.connect(url, open_timeout=60) as ws:
            await ws.send(json.dumps({"type": "agent_delete", "request_id": rid, "agent_id": aid}))
            while True:
                msg = json.loads(await asyncio.wait_for(ws.recv(), 60))
                if msg.get("request_id") == rid:
                    return msg

    # -- integration (LLM mode not built)
    def ingest(self, session: Session) -> None:
        raise NotImplementedError("Letta LLM mode (agent turns through the local gateway) is not built yet")

    def retrieve(self, query, customer_id, agent):
        return self.search_raw(query, customer_id, "user")

    def render(self, hits):
        return "\n\n".join(h.text for h in hits)

    # -- forensics
    def scan(self) -> list[RawRecord]:
        return self.records()

    def scan_all(self) -> list[RawRecord]:
        """Live memory lines, every MemFS repo on disk (also of deleted agents), every git object, and the
        conversation transcripts of the local backend."""
        recs = self.records()
        root = self.home / ".letta" / "lc-local-backend"
        for repo in sorted((root / "memfs").glob("*/memory")):
            live = self._agent_live(repo.parent.name)
            if not live:
                recs += [RawRecord(id=i, text=t, active=False, where="memfs_deleted_agent") for i, t in self._lines(repo)]
            if (repo / ".git").exists():
                out = subprocess.run(["git", "-C", str(repo), "cat-file", "--batch-all-objects", "--batch"],
                                     capture_output=True, check=True).stdout.decode("utf-8", "replace")
                recs.append(RawRecord(id=f"git:{repo.parent.name}", text=out, active=False, where="git_objects"))
        for f in (root / "conversations").rglob("*.json") if (root / "conversations").exists() else []:
            recs.append(RawRecord(id=f"conv:{f.parent.name}", text=f.read_text(errors="replace"), active=False,
                                  where="conversations"))
        return recs

    def disk_paths(self) -> list[str]:
        return [str(self.home / ".letta")]

    # -- snapshot/fork
    def fork(self, new_ns: str) -> "LettaStore":
        dst = Path(self.ctx.settings["data_dir"]) / "stores" / "letta" / new_ns
        if dst.exists():
            shutil.rmtree(dst)
        shutil.copytree(self.home, dst, symlinks=True)
        return LettaStore(self.ctx, self.config, new_ns)

    def drop(self) -> None:
        shutil.rmtree(self.home, ignore_errors=True)
