"""One LLM client interface. Backends: api (Anthropic API, paid), subscription (Claude Code CLI on the subscription,
0 USD), fake (deterministic, tests) and replay (from the call logs; no model calls of either kind).

Each role picks `backend: api | subscription` in config. Mode `llm.backend`: `live` (each role on its own backend),
`fake` or `replay` (all roles). Both live backends write the same JSONL records with the same request hash, so
replay needs zero model calls whichever backend produced a response.

Every call, from agents, the user simulator, conversation generation and the memory stores' own extraction,
goes through `LLMClient.call` (or `call_many` for batch stepping). The client:
- resolves the model and its pinned settings (max_tokens, effort, thinking) from the call's *role*;
- strips temperature/top_p/top_k (current Claude models reject them with a 400);
- marks the stable system prompt and tool list for prompt caching;
- refuses prompts over the configured token limit (Haiku's price rises above 100K tokens);
- asks the cost meter before the call and records the spend after it;
- logs the full request, response and usage to JSONL (this log is also the replay cache).
Paid calls need `llm.backend: live` (alias: anthropic) AND `llm.allow_paid: true` in config.
"""
from __future__ import annotations

import copy
import glob
import hashlib
import json
import os
import statistics
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Callable

from .cost import CostMeter, FatalRunError, UsageUnknown

FORBIDDEN_SAMPLING = ("temperature", "top_p", "top_k")
SDK_PARAMS = {"model", "messages", "system", "max_tokens", "tools", "tool_choice", "thinking", "metadata",
              "stop_sequences", "stream", "service_tier", "output_config"}


# The paid key never comes from ANTHROPIC_API_KEY (which other tools on the host would pick up and bill and bill). Sources,
# in order (the environment variable is primary):
#   1. the environment variable MGE_EXP_ANTHROPIC_KEY. Inside the harness container, docker-compose passes it through as
#      MGE_EXP_ANTHROPIC_KEY_FROM_VAR, so an unset or empty variable cannot mask the file (compose lets any
#      `environment:` entry, even an unset one, override `env_file`);
#   2. the key file ~/.config/mge/anthropic.env (line MGE_EXP_ANTHROPIC_KEY=...): loaded
#      by compose `env_file` inside the container, read directly on the host.
# It is read only when llm.allow_paid is true and handed to each Anthropic client explicitly as api_key.
PAID_KEY_ENV = "MGE_EXP_ANTHROPIC_KEY"
PAID_KEY_PASSTHROUGH_ENV = "MGE_EXP_ANTHROPIC_KEY_FROM_VAR"
PAID_KEY_FILE = "~/.config/mge/anthropic.env"
PAID_KEY_FILE_ENV = "MGE_EXP_KEY_FILE"      # tests only: another key-file path
FOREIGN_KEY_ENVS = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")
NO_PAID_KEY = "no-key-allow-paid-is-false"   # explicit placeholder, so no SDK falls back to ANTHROPIC_API_KEY
API_BASE_URL = "https://api.anthropic.com"    # explicit, so ANTHROPIC_BASE_URL in the environment is ignored


class MissingPaidKey(RuntimeError):
    pass


class ForeignKeyInEnvironment(RuntimeError):
    """ANTHROPIC_API_KEY or ANTHROPIC_AUTH_TOKEN is set where a paid run would start: refuse, so nothing can bill an
    agent's own key or mix the two."""


def _key_from_file(path: str) -> str:
    try:
        lines = Path(path).read_text().splitlines()
    except (FileNotFoundError, NotADirectoryError):
        return ""
    for ln in lines:
        k, sep, v = ln.strip().partition("=")
        if sep and k.strip().removeprefix("export ").strip() == PAID_KEY_ENV:
            return v.strip().strip("'\"")
    return ""


def paid_key_source() -> tuple[str, str]:
    """(key, source) from the first source with a non-empty key, else ("", "none"). Inside the container,
    env MGE_EXP_ANTHROPIC_KEY holds the file's value (env_file); on the host it is the variable itself."""
    for name in (PAID_KEY_PASSTHROUGH_ENV, PAID_KEY_ENV):
        if os.environ.get(name, "").strip():
            return os.environ[name].strip(), f"env {name}"
    path = os.environ.get(PAID_KEY_FILE_ENV) or PAID_KEY_FILE
    key = _key_from_file(path)
    return (key, f"file {path}") if key else ("", "none")


def paid_key(llm_cfg: dict[str, Any]) -> str:
    """The key for every Anthropic client (our SDK client, Mem0's and Graphiti's LLM configs). Without
    `allow_paid: true` nothing is read and clients get a placeholder that no API accepts. With it, the run is refused
    if ANTHROPIC_API_KEY or ANTHROPIC_AUTH_TOKEN is set, or if no source has a key."""
    if not llm_cfg.get("allow_paid"):
        return NO_PAID_KEY
    foreign = [k for k in FOREIGN_KEY_ENVS if os.environ.get(k)]
    if foreign:
        raise ForeignKeyInEnvironment(f"refusing a paid run: {', '.join(foreign)} is set in this environment; "
                                      f"the paid key comes only from {PAID_KEY_ENV}")
    key, _ = paid_key_source()
    if not key:
        raise MissingPaidKey(f"llm.allow_paid is true but no key: set the {PAID_KEY_ENV} variable or put "
                             f"{PAID_KEY_ENV}=... in {PAID_KEY_FILE}")
    return key


class PromptTooLarge(RuntimeError):
    pass


class ReplayMiss(RuntimeError):
    pass


class BatchNotCreated(RuntimeError):
    """batches.create failed: nothing was submitted, nothing is billed."""


class BatchOutcomeUnknown(FatalRunError):
    """A batch was created but its results could not be fetched: it may run and bill."""


class SubscriptionAuthError(FatalRunError):
    """A subscription call did not run on the subscription (apiKeySource != "none"): stop everything."""


class BadStopReason(RuntimeError):
    """The model refused or ran out of tokens: the trial is invalid (excluded and reported per cell)."""


BAD_STOP_REASONS = ("refusal", "max_tokens")


def classify_error(e: BaseException) -> tuple[bool, bool]:
    """(maybe_billed, retryable) for an exception from a backend call.
    Timeouts, connection errors and 5xx may have been processed (and billed): book the worst case, retry.
    429 and other 4xx were not processed: release; retry only 429. Anything else from a paid backend is treated
    as possibly billed and not retried."""
    status = getattr(e, "status_code", None)
    names = {c.__name__ for c in type(e).__mro__}
    if names & {"APITimeoutError", "APIConnectionError"}:
        return True, True
    if isinstance(status, int):
        if status >= 500:
            return True, True
        return False, status == 429
    return True, False


def usage_complete(usage: Any) -> bool:
    return isinstance(usage, dict) and isinstance(usage.get("input_tokens"), int) and isinstance(usage.get("output_tokens"), int)


class ModelRuleViolation(ValueError):
    """A request the model would reject with HTTP 400 (see llm.model_rules)."""


def check_model_rules(rules: dict[str, Any], p: dict[str, Any]) -> None:
    r = rules.get(p["model"])
    if r is None:
        return
    if (p.get("thinking") or {}).get("type") == "disabled":
        allowed = r.get("thinking_disabled", "always")
        effort = (p.get("output_config") or {}).get("effort")
        if allowed == "never" or (isinstance(allowed, list) and effort not in allowed):
            raise ModelRuleViolation(f"{p['model']} rejects thinking disabled at effort {effort}")
    tc = (p.get("tool_choice") or {}).get("type")
    if tc in ("any", "tool") and not r.get("forced_tool_choice", True):
        raise ModelRuleViolation(f"{p['model']} rejects forced tool_choice ({tc})")


def flatten(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Render a conversation as one user message, the only shape `claude -p` accepts. Used for subscription roles
    on either backend, so an API re-run sends the identical prompt."""
    turns = []
    for m in messages:
        c = m.get("content")
        text = c if isinstance(c, str) else "".join(b.get("text", "") for b in c or [] if b.get("type") == "text")
        turns.append(f'<turn role="{m["role"]}">\n{text}\n</turn>')
    body = ("The conversation so far, oldest first. You are the assistant; write only your next message.\n\n"
            + "\n".join(turns))
    return [{"role": "user", "content": body}]


def clean_blocks(content: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Response content blocks ready to send back as an assistant turn: drop null fields (e.g. citations: null)
    that model_dump() adds. Thinking blocks keep their signature, as multi-turn tool use requires."""
    return [{k: v for k, v in b.items() if v is not None} for b in content]


def canonical(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)


def _strip_cache_control(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {k: _strip_cache_control(v) for k, v in obj.items() if k != "cache_control"}
    if isinstance(obj, list):
        return [_strip_cache_control(v) for v in obj]
    return obj


def request_hash(params: dict[str, Any]) -> str:
    return hashlib.sha256(canonical(_strip_cache_control(params)).encode()).hexdigest()[:32]


def estimate_tokens(params: dict[str, Any]) -> int:
    """Conservative token estimate (about 3 characters per token) used for the guard and the cost check."""
    text = canonical({k: params.get(k) for k in ("system", "messages", "tools")})
    return len(text) // 3 + 16


def text_of(message: dict[str, Any]) -> str:
    return "".join(b.get("text", "") for b in message.get("content", []) if b.get("type") == "text")


def tool_uses(message: dict[str, Any]) -> list[dict[str, Any]]:
    return [b for b in message.get("content", []) if b.get("type") == "tool_use"]


def make_message(content: list[dict[str, Any]], model: str, input_tokens: int, output_tokens: int,
                 stop_reason: str | None = None) -> dict[str, Any]:
    if stop_reason is None:
        stop_reason = "tool_use" if any(b["type"] == "tool_use" for b in content) else "end_turn"
    return {"id": f"msg_fake_{uuid.uuid4().hex[:16]}", "type": "message", "role": "assistant", "model": model,
            "content": content, "stop_reason": stop_reason, "stop_sequence": None,
            "usage": {"input_tokens": input_tokens, "output_tokens": output_tokens,
                      "cache_read_input_tokens": 0, "cache_creation_input_tokens": 0}}


# ------------------------------------------------------------------ backends
class Backend:
    name = "base"
    paid = False

    def create(self, params: dict[str, Any], tags: dict[str, Any]) -> dict[str, Any]:
        raise NotImplementedError

    def create_batch(self, items: list[tuple[str, dict[str, Any], dict[str, Any]]]) -> dict[str, dict[str, Any]]:
        """items: (custom_id, params, tags). Returns custom_id -> message (or {'error': ...})."""
        out = {}
        for cid, params, tags in items:
            try:
                out[cid] = self.create(params, tags)
            except Exception as e:  # noqa: BLE001 - a failed item must not sink the batch
                out[cid] = {"error": repr(e)}
        return out


class AnthropicBackend(Backend):
    name = "anthropic"
    paid = True

    def __init__(self, cfg: dict[str, Any], http_client: Any = None):
        if not cfg.get("allow_paid"):
            raise RuntimeError("anthropic backend needs llm.allow_paid: true (paid runs are opt-in)")
        import anthropic  # imported lazily so fake runs never touch the SDK client
        # SDK retries are off: LLMClient retries and meters every attempt (an SDK retry would hide a billed attempt)
        self.client = anthropic.Anthropic(api_key=paid_key(cfg), base_url=API_BASE_URL, max_retries=0,
                                          timeout=cfg.get("timeout_s", 600), http_client=http_client)  # http_client: tests only
        self.poll_s = cfg.get("batch", {}).get("poll_s", 30)
        self.batch_retries = int(cfg.get("batch", {}).get("collect_retries", 8))
        self.retry_backoff_s = float(cfg.get("retry_backoff_s", 2.0))

    @staticmethod
    def _split(params: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
        known = {k: v for k, v in params.items() if k in SDK_PARAMS}
        extra = {k: v for k, v in params.items() if k not in SDK_PARAMS}
        return known, extra

    def create(self, params, tags):
        known, extra = self._split(params)
        resp = self.client.messages.create(**known, extra_body=extra or None)
        return resp.model_dump(mode="json")

    def count_tokens(self, params) -> int:
        known = {k: v for k, v in params.items() if k in ("model", "messages", "system", "tools", "tool_choice", "thinking")}
        return self.client.messages.count_tokens(**known).input_tokens

    def create_batch(self, items):
        """One Message Batch. Only a failure of batches.create itself means nothing was submitted (BatchNotCreated).
        Once a batch id exists, polling and result fetching are retried by id; if they still fail, the batch may run
        and bill, so BatchOutcomeUnknown is raised (the client books the worst case for every item and halts)."""
        reqs = [{"custom_id": cid, "params": params} for cid, params, _ in items]
        try:
            batch = self.client.messages.batches.create(requests=reqs)
        except Exception as e:
            raise BatchNotCreated(repr(e)) from e
        try:
            return self._collect(batch.id)
        except Exception as e:
            raise BatchOutcomeUnknown(f"batch {batch.id}: {e!r}") from e

    def _collect(self, batch_id: str) -> dict[str, dict[str, Any]]:
        def retrying(fn):
            for attempt in range(self.batch_retries + 1):
                try:
                    return fn()
                except Exception as e:  # noqa: BLE001
                    _, retryable = classify_error(e)   # timeouts, connection errors, 429, 5xx
                    if attempt == self.batch_retries or not retryable:
                        raise
                    time.sleep(min(60.0, self.retry_backoff_s * 2 ** attempt))

        while retrying(lambda: self.client.messages.batches.retrieve(batch_id)).processing_status != "ended":
            time.sleep(self.poll_s)
        out: dict[str, dict[str, Any]] = {}
        for entry in retrying(lambda: list(self.client.messages.batches.results(batch_id))):
            if entry.result.type == "succeeded":
                out[entry.custom_id] = entry.result.message.model_dump(mode="json")
            else:
                out[entry.custom_id] = {"error": entry.result.type, "detail": entry.result.model_dump(mode="json")}
        return out


class SubscriptionBackend(Backend):
    """Claude Code CLI on the subscription (harness/cli_runner.py): our system prompt replaces Claude Code's, no
    tools, no API key. The request must be flattened (system + one user text message; see `flatten`). The CLI pins
    only the model, --effort and the CLI version; thinking and max_tokens stay in the logged request so an API
    re-run (a method change, DESIGN §2.8) sends the identical prompt."""
    name = "subscription"
    paid = False

    def __init__(self, cfg: dict[str, Any]):
        sub = cfg.get("subscription", {})
        self.transport = sub.get("transport", "relay")
        self.cli = sub.get("cli", "claude")
        self.socket = sub.get("socket", "data/cli-relay.sock")
        self.timeout_s = float(sub.get("timeout_s", 900))
        self.max_concurrent = int(sub.get("max_concurrent", 2))

    def create(self, params, tags):
        from . import cli_runner
        sysv = params.get("system", "")
        system = "".join(b.get("text", "") for b in sysv) if isinstance(sysv, list) else str(sysv)
        msgs = params.get("messages", [])
        if len(msgs) != 1 or msgs[0]["role"] != "user":
            raise ValueError("subscription backend needs a flattened request (one user message); set flatten: true")
        c = msgs[0]["content"]
        prompt = c if isinstance(c, str) else "".join(b.get("text", "") for b in c)
        effort = (params.get("output_config") or {}).get("effort")
        try:
            if self.transport == "local":
                return cli_runner.run_cli(self.cli, params["model"], effort, system, prompt, self.timeout_s)
            return cli_runner.relay_call(self.socket, params["model"], effort, system, prompt, self.timeout_s)
        except cli_runner.WrongAuth as e:
            raise SubscriptionAuthError(str(e)) from e

    def create_batch(self, items):
        from concurrent.futures import ThreadPoolExecutor

        def one(item):
            cid, params, tags = item
            try:
                return cid, self.create(params, tags)
            except SubscriptionAuthError:
                raise
            except Exception as e:  # noqa: BLE001
                return cid, {"error": repr(e)}

        with ThreadPoolExecutor(max_workers=self.max_concurrent) as ex:
            return dict(ex.map(one, items))


class ReplayBackend(Backend):
    """Serves responses from earlier call logs, keyed by the request hash."""
    name = "replay"

    def __init__(self, cfg: dict[str, Any], fallback: Backend | None = None):
        self.cache: dict[str, list[dict[str, Any]]] = {}
        self.cursor: dict[str, int] = {}
        self.origin: dict[str, list[str]] = {}
        for pattern in cfg.get("replay", {}).get("paths", []):
            for path in sorted(glob.glob(pattern)):
                for line in Path(path).read_text().splitlines():
                    rec = json.loads(line)
                    if rec.get("response") and rec.get("error") in (None, "bad_stop_reason"):
                        self.cache.setdefault(rec["request_hash"], []).append(rec["response"])
                        self.origin.setdefault(rec["request_hash"], []).append(rec.get("backend", "?"))
        self.fallback = fallback
        self.misses = 0
        self.hits = 0
        self.sources: set[str] = set()   # backends that produced the replayed responses (provenance)

    def create(self, params, tags):
        h = request_hash(params)
        if h in self.cache:
            i = self.cursor.get(h, 0)
            j = min(i, len(self.cache[h]) - 1)   # repeated identical requests replay in order
            self.cursor[h] = i + 1
            self.hits += 1
            self.sources.add(self.origin[h][j])
            return copy.deepcopy(self.cache[h][j])
        self.misses += 1
        if self.fallback is not None:
            return self.fallback.create(params, tags)
        raise ReplayMiss(f"no cached response for request {h} (role={tags.get('role')})")


# ------------------------------------------------------------------ client
class LLMClient:
    def __init__(self, cfg: dict[str, Any], backend: Backend, meter: CostMeter, log_path: str | Path,
                 run_id: str = "run", backends: dict[str, Backend] | None = None):
        self.cfg = cfg
        self.backend = backend                                  # default (and the only one in fake/replay modes)
        self.backends: dict[str, Backend] = backends or {"api": backend, "subscription": backend}
        self.served: dict[str, int] = {}                        # backend|role|requested|served|cli version -> calls
        self.meter = meter
        self.roles: dict[str, dict[str, Any]] = cfg["roles"]
        self.model_swap: str | None = cfg.get("model_swap")
        self.limit = int(cfg.get("prompt_token_limit", 100_000))
        self.caching = bool(cfg.get("prompt_caching", True))
        self.count_fake = bool(cfg.get("count_fake_cost", False))
        self.run_id = run_id
        self.log_path = Path(log_path)
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        self.context: dict[str, Any] = {}  # set by the runner (trial id etc.), copied into every log record
        self.calls = 0
        self.usage_by_trial: dict[str, dict[str, float]] = {}  # tags['trial'] -> summed usage and cost
        # Once a fatal error (cap reached, unknown usage) is raised, every later call raises it again without
        # touching the API. Stores that catch and retry exceptions (Graphiti retries any error twice, Mem0 wraps
        # them in LLMError) therefore cannot keep spending after the run should have stopped.
        self.halted: FatalRunError | None = None

    # -- request preparation
    def backend_for(self, role: str) -> Backend:
        return self.backends[self.roles[role].get("backend", "api")]

    @property
    def source(self) -> str:
        """Provenance of the responses: the mode, or for replay the backends that produced the replayed calls."""
        b = self.backend
        if isinstance(b, ReplayBackend):
            return "+".join(sorted(b.sources)) or "replay"
        return self.cfg.get("backend", b.name)

    def model_for(self, role: str) -> str:
        r = self.roles[role]
        if self.model_swap and r.get("agent"):
            return self.model_swap
        return r["model"]

    def prepare(self, role: str, params: dict[str, Any]) -> dict[str, Any]:
        if role not in self.roles:
            raise KeyError(f"unknown LLM role {role!r}; add it under llm.roles")
        r = self.roles[role]
        p = {k: v for k, v in params.items() if k not in FORBIDDEN_SAMPLING and k != "extra_body"}
        if r.get("flatten"):
            p["messages"] = flatten(p.get("messages", []))
        p.update(params.get("extra_body") or {})
        for k in FORBIDDEN_SAMPLING:
            p.pop(k, None)
        p["model"] = self.model_for(role)
        p["max_tokens"] = int(r.get("max_tokens", p.get("max_tokens", 2048)))
        if r.get("effort"):
            p.setdefault("output_config", {})["effort"] = r["effort"]
        th = r.get("thinking", "disabled")
        if th == "disabled":
            p["thinking"] = {"type": "disabled"}
        elif th == "adaptive":
            p["thinking"] = {"type": "adaptive"}
        elif isinstance(th, int):
            p["thinking"] = {"type": "enabled", "budget_tokens": th}
        p.update(r.get("extra_params", {}))
        check_model_rules(self.cfg.get("model_rules", {}), p)
        if self.caching:
            p = self._add_cache_control(p)
        return p

    @staticmethod
    def _add_cache_control(p: dict[str, Any]) -> dict[str, Any]:
        p = copy.deepcopy(p)
        sysv = p.get("system")
        if isinstance(sysv, str) and sysv:
            p["system"] = [{"type": "text", "text": sysv, "cache_control": {"type": "ephemeral"}}]
        elif isinstance(sysv, list) and sysv:
            sysv[0] = {**sysv[0], "cache_control": {"type": "ephemeral"}}  # stable prefix block
        if p.get("tools"):
            p["tools"][-1] = {**p["tools"][-1], "cache_control": {"type": "ephemeral"}}
        return p

    def _guard(self, role: str, params: dict[str, Any], tags: dict[str, Any]) -> int:
        est = estimate_tokens(params)
        if est > self.limit:
            self._log({"role": role, "tags": tags, "model": params["model"], "error": "prompt_too_large",
                       "est_input_tokens": est, "request_hash": request_hash(params)})
            raise PromptTooLarge(f"{role}: estimated {est} prompt tokens > limit {self.limit}")
        return est

    # -- calls
    def call(self, role: str, params: dict[str, Any], tags: dict[str, Any] | None = None) -> dict[str, Any]:
        if self.halted is not None:
            raise self.halted
        try:
            return self._call(role, params, tags)
        except FatalRunError as e:
            self.halted = e
            raise

    def _call(self, role: str, params: dict[str, Any], tags: dict[str, Any] | None = None) -> dict[str, Any]:
        tags = {**self.context, **(tags or {}), "role": role}
        p = self.prepare(role, params)
        est = self._guard(role, p, tags)
        b = self.backend_for(role)
        attempts = 1 + (int(self.cfg.get("max_retries", 4)) if b.paid else 0)
        for attempt in range(1, attempts + 1):
            reserved = self.meter.check(p["model"], est, p["max_tokens"]) if self._metered(b) else 0.0
            t0 = time.time()
            try:
                resp = b.create(p, tags)
            except Exception as e:
                billed, retryable = classify_error(e) if b.paid else (False, False)
                booked = 0.0
                if self._metered(b):
                    if billed:
                        booked = self.meter.book_worst_case(p["model"], reserved, f"attempt{attempt}", repr(e)[:200])
                    else:
                        self.meter.release(reserved)
                self._log({"role": role, "tags": tags, "model": p["model"], "request_hash": request_hash(p),
                           "request": p, "error": repr(e), "attempt": attempt, "booked_worst_case_usd": booked,
                           "latency_s": time.time() - t0, "api_mode": "standard", "backend": b.name})
                if retryable and attempt < attempts:
                    time.sleep(min(60.0, float(self.cfg.get("retry_backoff_s", 2.0)) * 2 ** (attempt - 1)))
                    continue
                raise
            return self._finish(role, p, tags, resp, reserved, time.time() - t0, batch=False, b=b)
        raise AssertionError("unreachable")

    def call_many(self, items: list[tuple[str, dict[str, Any], dict[str, Any]]]) -> tuple[list[dict[str, Any]], float]:
        """Batch call. items: (role, params, tags). Returns (responses in order, batch latency in seconds).
        A response is {'error': ...} for a failed item. Batches bill only succeeded items, so failed items release
        their reservation. A fatal error (unknown usage) is raised after every item has been recorded."""
        if self.halted is not None:
            raise self.halted
        try:
            return self._call_many(items)
        except FatalRunError as e:
            self.halted = e
            raise

    def _call_many(self, items: list[tuple[str, dict[str, Any], dict[str, Any]]]) -> tuple[list[dict[str, Any]], float]:
        prepared, reservations = [], []
        try:
            for i, (role, params, tags) in enumerate(items):
                tags = {**self.context, **(tags or {}), "role": role}
                b = self.backend_for(role)
                p = self.prepare(role, params)
                est = self._guard(role, p, tags)
                reservations.append(self.meter.check(p["model"], est, p["max_tokens"], batch=True) if self._metered(b) else 0.0)
                prepared.append((f"r{i}", role, p, tags, b))
        except Exception:
            for r in reservations:
                self.meter.release(r)
            raise
        t0 = time.time()
        results: dict[str, dict[str, Any]] = {}
        groups: dict[int, list] = {}
        for item in prepared:
            groups.setdefault(id(item[4]), []).append(item)
        fatal: BaseException | None = None
        unknown: set[str] = set()   # items whose billing is unknown: worst case booked
        group_error: dict[str, str] = {}
        for group in groups.values():   # API items go to one Message Batch; subscription items run 2 at a time
            b = group[0][4]
            try:
                results.update(b.create_batch([(cid, p, tags) for cid, _, p, tags, _ in group]))
            except FatalRunError as e:
                # created but outcome unknown (or a wrong-auth subscription call): this group may have been billed
                fatal = fatal or e
                for item in group:
                    unknown.add(item[0]) if b.paid else group_error.__setitem__(item[0], repr(e))
            except Exception as e:  # noqa: BLE001 - e.g. BatchNotCreated: nothing was submitted, release
                for item in group:
                    group_error[item[0]] = repr(e)
            else:
                missing = [item[0] for item in group if item[0] not in results]
                if b.paid and missing:
                    # the batch exists but did not report these items: they may have run, so never release
                    unknown.update(missing)
                    fatal = fatal or BatchOutcomeUnknown(f"{len(missing)} item(s) missing from batch results")
        latency = time.time() - t0
        out: list[dict[str, Any]] = []
        for (cid, role, p, tags, b), r in zip(prepared, reservations):
            if cid in unknown:
                booked = self.meter.book_worst_case(p["model"], r, cid, f"batch outcome unknown: {fatal!r}"[:200]) \
                    if self._metered(b) else 0.0
                self._log({"role": role, "tags": tags, "model": p["model"], "request_hash": request_hash(p),
                           "request": p, "error": "batch_outcome_unknown", "booked_worst_case_usd": booked,
                           "api_mode": "batch", "backend": b.name})
                out.append({"error": "batch_outcome_unknown"})
                continue
            res = {"error": group_error[cid]} if cid in group_error else results.get(cid, {"error": "missing from batch results"})
            if "error" in res:
                self.meter.release(r)
                self._log({"role": role, "tags": tags, "model": p["model"], "request_hash": request_hash(p),
                           "request": p, "error": res["error"], "api_mode": "batch", "backend": b.name})
                out.append(res)
                continue
            try:
                out.append(self._finish(role, p, tags, res, r, latency, batch=True, b=b))
            except FatalRunError as e:
                fatal = fatal or e
                out.append({"error": repr(e)})
            except Exception as e:  # noqa: BLE001 - e.g. a refusal: this item fails, the others go on
                out.append({"error": repr(e)})
        if fatal is not None:
            raise fatal
        return out, latency

    def _metered(self, b: Backend | None = None) -> bool:
        b = b or self.backend
        return b.paid or (self.count_fake and b.name == "fake")

    def _finish(self, role, p, tags, resp, reserved, latency, batch, b: Backend | None = None) -> dict[str, Any]:
        b = b or self.backend
        usage = resp.get("usage")
        if not usage_complete(usage) and not self._metered(b):
            # free backends: log the gap, count zeros (no money is at stake)
            usage = {"input_tokens": 0, "output_tokens": 0, **(usage or {}), "usage_missing": True}
            resp = {**resp, "usage": usage}
        if not usage_complete(usage):
            # fail closed: the call was billed but we cannot tell how much
            booked = self.meter.book_worst_case(p["model"], reserved, resp.get("id", ""), "usage missing") \
                if self._metered(b) else 0.0
            self._log({"role": role, "tags": tags, "model": p["model"], "request_hash": request_hash(p), "request": p,
                       "response": resp, "error": "usage_missing", "backend": b.name, "booked_worst_case_usd": booked,
                       "api_mode": "batch" if batch else "standard"})
            raise UsageUnknown(f"{role}: response without usage; booked {booked:.4f} USD worst case and stopped")
        if self._metered(b):
            usd = self.meter.record(p["model"], usage, batch, reserved, call_id=resp.get("id", ""))
        else:
            usd = 0.0
            if b.name == "subscription":   # ledger line at 0 USD, tokens kept for the record
                self.meter.record_free(p["model"], usage, call_id=resp.get("id", ""), source="subscription")
        cli = resp.get("cli") or {}
        key = "|".join([b.name, role, p["model"], str(resp.get("model")), str(cli.get("version", ""))])
        with self._lock:
            self.served[key] = self.served.get(key, 0) + 1
        shadow = self.meter.prices.cost(p["model"], usage, batch)
        with self._lock:
            acc = self.usage_by_trial.setdefault(str(tags.get("trial", "")), {})
            for k in ("input_tokens", "output_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"):
                acc[k] = acc.get(k, 0) + (usage.get(k, 0) or 0)
            acc["usd"] = acc.get("usd", 0.0) + usd
            acc["shadow_usd"] = acc.get("shadow_usd", 0.0) + shadow
            acc["calls"] = acc.get("calls", 0) + 1
            acc.setdefault("stop_reasons", {})
            sr = str(resp.get("stop_reason"))
            acc["stop_reasons"][sr] = acc["stop_reasons"].get(sr, 0) + 1
        self._log({"role": role, "tags": tags, "model": p["model"], "request_hash": request_hash(p), "request": p,
                   "response": resp, "usage": usage, "usd": usd, "shadow_usd": shadow, "latency_s": latency,
                   "stop_reason": resp.get("stop_reason"), "api_mode": "batch" if batch else "standard",
                   "backend": b.name, **({"cli": cli} if cli else {}),
                   **({"error": "bad_stop_reason"} if resp.get("stop_reason") in BAD_STOP_REASONS else {})})
        if resp.get("stop_reason") in BAD_STOP_REASONS:
            raise BadStopReason(f"{role}: stop_reason={resp.get('stop_reason')}")
        total_in = sum(usage.get(k, 0) or 0 for k in ("input_tokens", "cache_read_input_tokens", "cache_creation_input_tokens"))
        if total_in > self.limit:
            self._log({"role": role, "tags": tags, "model": p["model"], "error": "prompt_too_large_actual",
                       "input_tokens": total_in})
            raise PromptTooLarge(f"{role}: actual prompt {total_in} tokens > limit {self.limit}")
        return resp

    def _log(self, rec: dict[str, Any]) -> None:
        rec = {"ts": time.time(), "run": self.run_id, "backend": self.backend.name, **rec}
        if isinstance(self.backend, ReplayBackend):
            rec["backend"] = "replay"
        with self._lock:
            self.calls += 1
            with self.log_path.open("a") as f:
                f.write(canonical(rec) + "\n")


class BatchLatencyTracker:
    """Decides when batch stepping is too slow: switch to the standard API once the median batch-turn
    latency exceeds the threshold (default 15 minutes)."""

    def __init__(self, threshold_s: float = 900.0, min_samples: int = 1):
        self.threshold_s = threshold_s
        self.min_samples = min_samples
        self.latencies: list[float] = []

    def add(self, latency_s: float) -> None:
        self.latencies.append(latency_s)

    def too_slow(self) -> bool:
        return len(self.latencies) >= self.min_samples and statistics.median(self.latencies) > self.threshold_s


def build_client(llm_cfg: dict[str, Any], meter: CostMeter, log_path: str | Path, run_id: str,
                 fake_factory: Callable[[], Backend] | None = None) -> LLMClient:
    kind = llm_cfg.get("backend", "fake")
    if kind in ("live", "anthropic"):
        wanted = {r.get("backend", "api") for r in llm_cfg["roles"].values()}
        backends: dict[str, Backend] = {}
        if "subscription" in wanted:
            backends["subscription"] = SubscriptionBackend(llm_cfg)
        if "api" in wanted:
            backends["api"] = AnthropicBackend(llm_cfg)
            meter.acquire_paid_run_lock()
        default = backends.get("api") or backends["subscription"]
        return LLMClient(llm_cfg, default, meter, log_path, run_id, backends={**{"api": default, "subscription": default}, **backends})
    if kind == "fake":
        from .fake_llm import FakeBackend
        backend: Backend = fake_factory() if fake_factory else FakeBackend(llm_cfg.get("fake", {}))
    elif kind == "replay":
        fb = None
        if llm_cfg.get("replay", {}).get("on_miss") == "fake":
            from .fake_llm import FakeBackend
            fb = FakeBackend(llm_cfg.get("fake", {}))
        backend = ReplayBackend(llm_cfg, fallback=fb)
    else:
        raise ValueError(f"unknown llm backend {kind!r}")
    return LLMClient(llm_cfg, backend, meter, log_path, run_id)
