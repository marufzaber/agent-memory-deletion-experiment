"""Run one model call through the Claude Code CLI on the subscription (no API key). Standard library only, so the
same code runs inside the harness container (transport "local") and on the host as a relay (transport "relay").

Why a relay: the subscription login lives on the host (CLAUDE_CONFIG_DIR); the harness runs in Docker. The relay is
a small host process that listens on a Unix socket inside the repo's data/ directory (bind-mounted into the
container), builds the fixed `claude -p` command itself (the container can only send model/effort/system/prompt,
never arbitrary arguments), and keeps the credentials on the host.

    python3 harness/cli_runner.py serve --socket data/cli-relay.sock      # on the host, during generation

Every call:
- runs `claude -p` with our system prompt replacing Claude Code's (--system-prompt), no tools (--tools ""),
  --safe-mode, --setting-sources user, --strict-mcp-config, --no-session-persistence;
- runs `env -u ANTHROPIC_API_KEY -u MGE_EXP_ANTHROPIC_KEY claude -p ...` with ANTHROPIC_*, MGE_EXP_* and Claude
  Code session variables also removed from its environment, so it cannot bill an API key;
- first runs a pre-flight on the CLI's settings (preflight(): no apiKeyHelper, no ANTHROPIC_*/Bedrock/Vertex env
  block, no stored API key), so a call that could bill an API key never starts;
- refuses the result unless the CLI reports apiKeySource "none" (subscription auth);
- runs at most 2 at once (a process-wide semaphore; the relay has its own).
"""
from __future__ import annotations

import argparse
import json
import os
import socket
import socketserver
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

MAX_CONCURRENT = 2
_sem = threading.BoundedSemaphore(MAX_CONCURRENT)
_version_cache: dict[str, str] = {}
STRIP_PREFIXES = ("ANTHROPIC_", "CLAUDE_CODE_", "MGE_EXP_")
STRIP_EXACT = {"CLAUDECODE", "CLAUDE_PID", "CLAUDE_EFFORT", "CLAUDE_AGENT_SDK_VERSION"}


class CLIError(RuntimeError):
    pass


class WrongAuth(CLIError):
    """The CLI did not run on the subscription (apiKeySource != "none")."""


class UnsafeCLISettings(WrongAuth):
    """Pre-flight: the CLI's settings could make it bill something other than the subscription."""


# Claude Code settings that make the CLI authenticate with something other than the subscription login.
BAD_SETTING_KEYS = ("apiKeyHelper", "awsAuthRefresh", "awsCredentialExport", "gcpAuthRefresh")
MANAGED_SETTINGS = "/etc/claude-code/managed-settings.json"   # policy settings load whatever --setting-sources says
# TODO if Claude Code adds managed-settings drop-ins (managed-settings.d/), read them here too; the post-hoc
# apiKeySource check covers them meanwhile.


def _bad_env_name(name: str) -> bool:
    n = name.upper()
    return n.startswith("ANTHROPIC_") or any(x in n for x in ("BEDROCK", "VERTEX", "FOUNDRY"))


def _read_json(path: Path, tries: int = 3) -> dict[str, Any] | None:
    for i in range(tries):
        try:
            return json.loads(path.read_text())
        except FileNotFoundError:
            return None
        except (json.JSONDecodeError, OSError):
            if i == tries - 1:
                raise
            time.sleep(0.2)   # another process may be rewriting it
    return None


def preflight(env: dict[str, str] | None = None) -> None:
    """Before any CLI call: refuse if the settings the CLI will load (user settings in $CLAUDE_CONFIG_DIR or
    ~/.claude, and managed policy settings) set apiKeyHelper or cloud-auth helpers, or an env block with ANTHROPIC_*,
    Bedrock, Vertex or Foundry variables; or if the CLI's global config holds a stored API key (primaryApiKey). The
    post-hoc apiKeySource check stays as a second line of defence; this one stops a billed call before it happens.
    An unreadable settings file also refuses (fail closed)."""
    env = clean_env() if env is None else env
    home = Path(env.get("HOME") or Path.home())
    cfg_dir = Path(env["CLAUDE_CONFIG_DIR"]) if env.get("CLAUDE_CONFIG_DIR") else home / ".claude"
    problems: list[str] = []
    for path in (cfg_dir / "settings.json", Path(MANAGED_SETTINGS)):
        try:
            data = _read_json(path)
        except Exception as e:  # noqa: BLE001
            problems.append(f"{path}: unreadable ({type(e).__name__})")
            continue
        if not data:
            continue
        problems += [f"{path}: {k}" for k in BAD_SETTING_KEYS if data.get(k)]
        problems += [f"{path}: env.{k}" for k in (data.get("env") or {}) if _bad_env_name(k)]
    global_cfg = cfg_dir / ".claude.json" if env.get("CLAUDE_CONFIG_DIR") else home / ".claude.json"
    try:
        g = _read_json(global_cfg) or {}
        if g.get("primaryApiKey"):
            problems.append(f"{global_cfg}: primaryApiKey (an API key login)")
    except Exception as e:  # noqa: BLE001
        problems.append(f"{global_cfg}: unreadable ({type(e).__name__})")
    if problems:
        raise UnsafeCLISettings("refusing subscription CLI calls, settings could bill an API key: " + "; ".join(problems))


def clean_env() -> dict[str, str]:
    return {k: v for k, v in os.environ.items() if not k.startswith(STRIP_PREFIXES) and k not in STRIP_EXACT}


def build_command(cli: str, model: str, effort: str | None, system: str) -> list[str]:
    # `env -u` on top of the cleaned environment: neither key variable can reach the CLI, whatever the caller's env
    cmd = ["env", "-u", "ANTHROPIC_API_KEY", "-u", "MGE_EXP_ANTHROPIC_KEY", "-u", "MGE_EXP_ANTHROPIC_KEY_FROM_VAR", cli, "-p", "--model", model, "--output-format", "stream-json", "--verbose",
           "--system-prompt", system, "--tools", "", "--safe-mode", "--setting-sources", "user",
           "--strict-mcp-config", "--no-session-persistence"]
    if effort:
        cmd += ["--effort", effort]
    return cmd


def cli_version(cli: str) -> str:
    if cli not in _version_cache:
        out = subprocess.run([cli, "--version"], capture_output=True, text=True, env=clean_env(), timeout=60)
        _version_cache[cli] = out.stdout.strip()
    return _version_cache[cli]


def parse_stream(stdout: str) -> dict[str, Any]:
    init, result, last_msg = {}, None, {}
    for line in stdout.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        ev = json.loads(line)
        if ev.get("type") == "system" and ev.get("subtype") == "init":
            init = ev
        elif ev.get("type") == "assistant":
            last_msg = ev.get("message") or {}
        elif ev.get("type") == "result":
            result = ev
    if result is None:
        raise CLIError("no result event in CLI output")
    return {"init": init, "result": result, "message": last_msg}


def run_cli(cli: str, model: str, effort: str | None, system: str, prompt: str, timeout_s: float = 900) -> dict[str, Any]:
    """Run one call. Returns an Anthropic-Message-shaped dict plus a `cli` record (version, auth, model, cost)."""
    cmd = build_command(cli, model, effort, system)
    preflight()
    with _sem:
        t0 = time.time()
        proc = subprocess.run(cmd, input=prompt, capture_output=True, text=True, env=clean_env(), timeout=timeout_s)
        elapsed = time.time() - t0
    if proc.returncode != 0 and '"type":"result"' not in proc.stdout.replace(" ", ""):
        raise CLIError(f"claude exited {proc.returncode}: {proc.stderr.strip()[-500:]}")
    ev = parse_stream(proc.stdout)
    init, res, msg = ev["init"], ev["result"], ev["message"]
    auth = init.get("apiKeySource")
    if auth != "none":
        raise WrongAuth(f"CLI apiKeySource={auth!r}, expected 'none' (subscription); refusing the result")
    if res.get("is_error"):
        raise CLIError(f"CLI result error: {res.get('subtype')}: {str(res.get('result'))[:300]}")
    usage = res.get("usage") or msg.get("usage") or {}
    served_model = msg.get("model") or init.get("model") or model
    stop = msg.get("stop_reason") or res.get("stop_reason") or "end_turn"
    return {
        "id": f"cli_{res.get('session_id', '')}", "type": "message", "role": "assistant", "model": served_model,
        "content": [{"type": "text", "text": res.get("result") or ""}], "stop_reason": stop, "stop_sequence": None,
        "usage": {k: usage.get(k, 0) or 0 for k in ("input_tokens", "output_tokens", "cache_read_input_tokens",
                                                   "cache_creation_input_tokens")},
        "cli": {"version": init.get("claude_code_version") or cli_version(cli), "apiKeySource": auth,
                "model": served_model, "requested_model": model, "effort": effort,
                "reported_cost_usd": res.get("total_cost_usd"), "duration_s": round(elapsed, 2),
                "model_usage": res.get("modelUsage")},
    }


# ---------------------------------------------------------------- relay (host side) and client (container side)
class _Handler(socketserver.StreamRequestHandler):
    def handle(self) -> None:
        req = json.loads(self.rfile.readline())
        try:
            out = {"ok": run_cli(self.server.cli, req["model"], req.get("effort"), req["system"], req["prompt"],
                                 req.get("timeout_s", 900))}
        except Exception as e:  # noqa: BLE001 - report to the client
            out = {"error": f"{type(e).__name__}: {e}", "wrong_auth": isinstance(e, WrongAuth)}
        self.wfile.write((json.dumps(out) + "\n").encode())


class _Server(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    daemon_threads = True


def serve(socket_path: str, cli: str) -> None:
    preflight()   # refuse to start a relay whose CLI settings could bill an API key
    if os.path.exists(socket_path):
        os.unlink(socket_path)
    srv = _Server(socket_path, _Handler)
    srv.cli = cli  # type: ignore[attr-defined]
    os.chmod(socket_path, 0o600)
    print(f"cli relay on {socket_path} using {cli} ({cli_version(cli)}), max {MAX_CONCURRENT} at once", flush=True)
    srv.serve_forever()


def relay_call(socket_path: str, model: str, effort: str | None, system: str, prompt: str,
               timeout_s: float = 900) -> dict[str, Any]:
    if not os.path.exists(socket_path):
        raise CLIError(f"no CLI relay at {socket_path}; start it on the host: python3 harness/cli_runner.py serve "
                       f"--socket {socket_path}")
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as s:
        s.settimeout(timeout_s + 60)
        s.connect(socket_path)
        s.sendall((json.dumps({"model": model, "effort": effort, "system": system, "prompt": prompt,
                               "timeout_s": timeout_s}) + "\n").encode())
        buf = b""
        while not buf.endswith(b"\n"):
            chunk = s.recv(65536)
            if not chunk:
                break
            buf += chunk
    out = json.loads(buf)
    if "error" in out:
        raise (WrongAuth if out.get("wrong_auth") else CLIError)(out["error"])
    return out["ok"]


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("serve")
    s.add_argument("--socket", default="data/cli-relay.sock")
    s.add_argument("--cli", default="claude")
    t = sub.add_parser("once", help="one call, for a smoke check")
    t.add_argument("--cli", default="claude")
    t.add_argument("--model", required=True)
    t.add_argument("--effort", default="low")
    t.add_argument("--system", default="You are a test endpoint.")
    t.add_argument("--prompt", default="Reply with the single word OK.")
    a = ap.parse_args()
    if a.cmd == "serve":
        serve(a.socket, a.cli)
    else:
        r = run_cli(a.cli, a.model, a.effort, a.system, a.prompt)
        print(json.dumps({"text": r["content"][0]["text"], "stop": r["stop_reason"], "usage": r["usage"],
                          "cli": {k: v for k, v in r["cli"].items() if k != "model_usage"}}))
        sys.exit(0)
