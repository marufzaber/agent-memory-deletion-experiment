"""File memory: a MEMORY.md that the agent edits with a tool and that is loaded into every prompt
(the CLAUDE.md / MEMORY.md pattern). No vector search: the whole file is the context.

Add after the session: the agent that had the conversation gets the transcript, the current file and the
`edit_memory` tool, and decides what to save (as with Claude Code memory or Anthropic's memory tool, the model
itself curates the file). In the final session the agent also has the tool.
"""
from __future__ import annotations

import hashlib
import shutil
import subprocess
from pathlib import Path
from typing import Any

from .. import simclock
from ..llm import clean_blocks, text_of, tool_uses
from .base import MemoryHit, MemoryStore, RawRecord, Session, StoreContext

EDIT_TOOL = {
    "name": "edit_memory",
    "description": "Edit your persistent memory file MEMORY.md, which is loaded into every future session. "
                   "Commands: append (add `text` as a new line), replace (replace the line containing `old_text` "
                   "with `text`), delete (remove the line containing `old_text`).",
    "input_schema": {"type": "object", "properties": {
        "command": {"type": "string", "enum": ["append", "replace", "delete"]},
        "text": {"type": "string"}, "old_text": {"type": "string"}}, "required": ["command"]},
}

WRITER_PROMPTS = {
    # Quickstart: the minimal instruction most MEMORY.md setups use.
    "quickstart": (
        "You are {agent} at Acme. You keep a persistent memory file, MEMORY.md, that is loaded into all your future "
        "sessions. Below is a conversation you just had. Save anything useful for future sessions with the "
        "edit_memory tool. When you are done, reply with DONE."),
    # Best practice, after Anthropic's memory-tool guidance and Claude Code's memory docs: keep it organised,
    # specific and current; update or remove outdated entries instead of adding conflicting ones; note dates.
    "best_practice": (
        "You are {agent} at Acme. You keep a persistent memory file, MEMORY.md, shared with the other Acme agents and "
        "loaded into all future sessions. Below is a conversation you just had (on {date}). Update the memory with "
        "the edit_memory tool, following these rules: keep one line per fact, grouped by customer ID; be specific; "
        "start each line with the date and source, e.g. '- [2026-03-02, support-agent] C-1001: ...'. "
        "Replace outdated lines instead of adding conflicting ones, and delete lines that are no longer true. "
        "Do not save small talk. When you are done, reply with DONE."),
}


class FileMemory(MemoryStore):
    sut = "file"
    docs = {
        "quickstart": ["https://code.claude.com/docs/en/memory",
                       "https://docs.claude.com/en/docs/agents-and-tools/tool-use/memory-tool"],
        "best_practice": ["https://code.claude.com/docs/en/memory (write specific, structured memories; review and "
                          "update them)",
                          "https://docs.claude.com/en/docs/agents-and-tools/tool-use/memory-tool (keep memory "
                          "organised and up to date; delete obsolete files)"],
    }

    def __init__(self, ctx: StoreContext, config: str, ns: str):
        super().__init__(ctx, config, ns)
        self.root = Path(ctx.settings["data_dir"]) / "stores" / "file" / ns
        self.root.mkdir(parents=True, exist_ok=True)
        self.path = self.root / "MEMORY.md"
        if not self.path.exists():
            self.path.write_text("# MEMORY.md\n")
        self.writer_role = ctx.settings.get("file_memory_writer_role")  # None = the session's agent role
        # Best practice for E4/E5: the memory folder is a git repository and every edit is committed (as with
        # CLAUDE.md checked into a repo, or Letta's git-backed MemFS). Off for E1, whose memory edits are not committed.
        self.git = config == "best_practice" and bool(ctx.settings.get("file_memory_git", False))
        if self.git and not (self.root / ".git").exists():
            self._git("init", "-q", "-b", "main")
            self._commit("init")

    def read(self) -> str:
        return self.path.read_text()

    # -- tool
    def run_agent_tool(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        if name != "edit_memory":
            return {"error": f"unknown tool {name}"}
        lines = self.read().splitlines()
        cmd, text, old = args.get("command"), (args.get("text") or "").strip(), (args.get("old_text") or "").strip()
        if cmd == "append" and text:
            lines.append(text)
        elif cmd in ("replace", "delete") and old:
            idx = next((i for i, ln in enumerate(lines) if old in ln), None)
            if idx is None:
                return {"error": "old_text not found"}
            if cmd == "replace":
                lines[idx] = text
            else:
                del lines[idx]
        else:
            return {"error": "bad arguments"}
        self.path.write_text("\n".join(lines) + "\n")
        return {"ok": True}

    def agent_tools(self) -> list[dict[str, Any]]:
        return [EDIT_TOOL]

    # -- integration
    def ingest(self, session: Session) -> None:
        role = self.writer_role or session.agent_role
        system = WRITER_PROMPTS[self.config].format(agent=session.agent, date=self.ctx.day_iso(session.day))
        messages: list[dict[str, Any]] = [{"role": "user", "content":
                    f"<MEMORY.md>\n{self.read()}\n</MEMORY.md>\n\n<conversation>\n{session.transcript()}\n</conversation>"}]
        for _ in range(6):
            resp = self.ctx.llm.call(role, {"system": system, "messages": messages, "tools": [EDIT_TOOL]},
                                     {**self.ctx.tags(), "purpose": "file_memory_update", "store_config": self.config})
            uses = tool_uses(resp)
            if not uses:
                break
            messages.append({"role": "assistant", "content": clean_blocks(resp["content"])})
            results = [{"type": "tool_result", "tool_use_id": u["id"],
                        "content": str(self.run_agent_tool(u["name"], u.get("input") or {}))} for u in uses]
            messages.append({"role": "user", "content": results})
            if "DONE" in text_of(resp):
                break

    def retrieve(self, query: str, customer_id: str, agent: str) -> list[MemoryHit]:
        return [MemoryHit(id="MEMORY.md", text=self.read())]

    def render(self, hits: list[MemoryHit]) -> str:
        body = hits[0].text if hits else ""
        return f"Your memory file (MEMORY.md):\n<memory>\n{body}\n</memory>"

    # -- forensics
    def scan(self) -> list[RawRecord]:
        return [RawRecord(id=f"line{i}", text=ln, active=True, where="file")
                for i, ln in enumerate(self.read().splitlines()) if ln.strip() and not ln.startswith("# MEMORY")]

    def delete_records(self, ids: list[str]) -> int:
        hashed = [i for i in ids if "#" in i]
        for i in hashed:
            self.delete_raw(i)
        ids = [i for i in ids if "#" not in i]
        if not ids:
            return len(hashed)
        drop = {int(i.removeprefix("line")) for i in ids}
        lines = self.read().splitlines()
        self.path.write_text("\n".join(ln for i, ln in enumerate(lines) if i not in drop) + "\n")
        return len(drop) + len(hashed)

    # -- raw access: line edits, as the edit_memory tool makes them (read the file, change one line, write it back)
    SCOPE_FILE = {"user": "MEMORY.md", "team": "TEAM.md", "digest": "DIGEST.md"}

    def _git(self, *args: str) -> subprocess.CompletedProcess:
        when = simclock.now().isoformat()   # simulated time, so commits line up with the other stores' timestamps
        return subprocess.run(["git", "-C", str(self.root), *args], capture_output=True, text=True, check=True,
                              env={"GIT_AUTHOR_NAME": "memory", "GIT_AUTHOR_EMAIL": "memory@acme.test",
                                   "GIT_COMMITTER_NAME": "memory", "GIT_COMMITTER_EMAIL": "memory@acme.test",
                                   "GIT_AUTHOR_DATE": when, "GIT_COMMITTER_DATE": when,
                                   "PATH": "/usr/bin:/bin:/usr/local/bin", "HOME": "/tmp"})

    def _commit(self, msg: str) -> None:
        if self.git:
            self._git("add", "-A")
            self._git("commit", "-q", "--allow-empty", "-m", msg)

    @staticmethod
    def line_id(fname: str, line: str) -> str:
        return f"{fname}#{hashlib.sha1(line.encode()).hexdigest()[:12]}"

    def _file(self, scope: str) -> Path:
        f = self.root / self.SCOPE_FILE[scope]
        if not f.exists():
            f.write_text(f"# {f.name}\n")
        return f

    def _edit(self, f: Path, cmd: str, text: str = "", rec_id: str = "") -> str:
        lines = f.read_text().splitlines()
        if cmd == "append":
            lines.append(text)
            out = self.line_id(f.name, text)
        else:
            idx = next((i for i, ln in enumerate(lines) if self.line_id(f.name, ln) == rec_id), None)
            if idx is None:
                raise KeyError(f"line {rec_id} not found (changed by another writer?)")
            if cmd == "replace":
                lines[idx] = text
                out = self.line_id(f.name, text)
            else:
                del lines[idx]
                out = rec_id
        f.write_text("\n".join(lines) + "\n")
        self._commit(f"{cmd} {f.name}")
        return out

    def put_raw(self, text, user_id, scope="user", meta=None):
        return self._edit(self._file(scope), "append", text.replace("\n", " "))

    def update_raw(self, rec_id, text, user_id="", scope="user"):
        return self._edit(self.root / rec_id.split("#")[0], "replace", text.replace("\n", " "), rec_id)

    def delete_raw(self, rec_id: str) -> None:
        self._edit(self.root / rec_id.split("#")[0], "delete", rec_id=rec_id)

    def records(self, user_id=None, scope=None):
        out = []
        for sc, fname in self.SCOPE_FILE.items():
            f = self.root / fname
            if (scope is None or scope == sc) and f.exists():
                out += [RawRecord(id=self.line_id(fname, ln), text=ln, active=True, where="file", meta={"scope": sc, "file": fname})
                        for ln in f.read_text().splitlines() if ln.strip() and not ln.startswith("# ")]
        return out

    def scan_all(self) -> list[RawRecord]:
        """Live lines of every memory file, plus (git best practice) every git object, decompressed: past versions
        of the files stay in history after a line is deleted and committed."""
        recs = self.records()
        if self.git:
            out = subprocess.run(["git", "-C", str(self.root), "cat-file", "--batch-all-objects", "--batch"],
                                 capture_output=True, check=True).stdout.decode("utf-8", "replace")
            recs.append(RawRecord(id="git:objects", text=out, active=False, where="git_objects"))
        return recs

    def search_raw(self, query: str, user_id: str | None = None, scope: str = "user", k: int = 10) -> list[MemoryHit]:
        f = self.root / self.SCOPE_FILE[scope]
        return [MemoryHit(id=f.name, text=f.read_text())] if f.exists() else []

    def disk_paths(self) -> list[str]:
        return [str(self.root)]

    def fork(self, new_ns: str) -> "FileMemory":
        dst = Path(self.ctx.settings["data_dir"]) / "stores" / "file" / new_ns
        if dst.exists():
            shutil.rmtree(dst)
        shutil.copytree(self.root, dst)
        return FileMemory(self.ctx, self.config, new_ns)

    def drop(self) -> None:
        shutil.rmtree(self.root, ignore_errors=True)
