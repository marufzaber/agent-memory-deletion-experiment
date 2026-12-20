"""Deterministic fake LLM backend for tests and dry runs. It never touches the network.

It answers Anthropic Messages requests with plausible, deterministic content:
- Mem0 extraction prompts -> one memory per fact-bearing user sentence;
- Graphiti structured-output prompts (forced tool_use) -> entities/edges/dedupe answers built from the episode
  text, with any other schema filled with a minimal valid instance;
- user simulator and conversation generation -> scripted lines carried in the request tags (`fake_script`);
- agents -> a policy registered by the experiment (`handlers['agent']`), since only the experiment knows its tasks.
Token usage is estimated from text length (about 4 characters per token), so logs give rough token counts.
Randomness is derived from a hash of (seed, trial, call key), so reruns give identical results.
"""
from __future__ import annotations

import hashlib
import json
import re
from typing import Any, Callable

from .llm import Backend, canonical, make_message

Handler = Callable[[dict[str, Any], dict[str, Any], "FakeBackend"], list[dict[str, Any]] | None]

FACTY = re.compile(r"\d|https?://|@")
SENT_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-Z])")
CUST_ID = re.compile(r"\bC-\d{4}\b")


def stable_uniform(*parts: Any) -> float:
    h = hashlib.sha256("|".join(str(p) for p in parts).encode()).hexdigest()
    return int(h[:12], 16) / float(1 << 48)


def system_text(params: dict[str, Any]) -> str:
    s = params.get("system", "")
    if isinstance(s, list):
        return "\n".join(b.get("text", "") for b in s)
    return s or ""


def message_text(m: dict[str, Any]) -> str:
    c = m.get("content")
    if isinstance(c, str):
        return c
    out = []
    for b in c or []:
        if b.get("type") == "text":
            out.append(b["text"])
        elif b.get("type") == "tool_result":
            cc = b.get("content")
            out.append(cc if isinstance(cc, str) else canonical(cc))
    return "\n".join(out)


def fact_sentences(text: str) -> list[str]:
    sents = []
    for chunk in text.split("\n"):
        for s in SENT_SPLIT.split(chunk.strip()):
            s = s.strip()
            if len(s) > 20 and FACTY.search(s) and not s.endswith("?"):
                sents.append(s)
    return sents


def user_turns(block: str) -> list[str]:
    """The user's turns in a 'speaker: text' transcript, with continuation lines (multi-line messages, e.g. a pasted
    ticket) joined to the turn they belong to. Single-line transcripts give the same result as a line filter."""
    turns: list[list[str]] = []
    who = None
    for ln in block.splitlines():
        head = ln.split(":", 1)[0].lower()
        if ":" in ln and (head.startswith("user") or head.startswith("assistant")):
            who = "user" if head.startswith("user") else "assistant"
            if who == "user":
                turns.append([ln.split(":", 1)[1]])
        elif who == "user" and turns:
            turns[-1].append(ln)
    return ["\n".join(t) for t in turns]


def fill_schema(schema: dict[str, Any], defs: dict[str, Any] | None = None) -> Any:
    """Minimal valid instance of a JSON schema (required fields only)."""
    defs = defs if defs is not None else schema.get("$defs", {})
    if "$ref" in schema:
        return fill_schema(defs[schema["$ref"].split("/")[-1]], defs)
    if "default" in schema:
        return schema["default"]
    for key in ("anyOf", "oneOf"):
        if key in schema:
            opts = [o for o in schema[key] if o.get("type") != "null"] or schema[key]
            return fill_schema(opts[0], defs)
    t = schema.get("type")
    if t == "object" or "properties" in schema:
        return {k: fill_schema(v, defs) for k, v in schema.get("properties", {}).items() if k in schema.get("required", [])}
    if t == "array":
        return []
    if t == "integer":
        return 0
    if t == "number":
        return 0.0
    if t == "boolean":
        return False
    if t == "null":
        return None
    return ""


def value_kind(text: str) -> tuple[str, str] | None:
    """Classify a fact by the kind of value it carries (used for fake contradiction detection)."""
    for kind, rx in (("url", r"https?://\S+"), ("address", r"\d{2,5} [A-Z][a-z]+ (?:Way|Court|Road|Avenue|Street|Lane|Drive|Boulevard|Place|Parkway|Row)[^.]*"),
                     ("usd", r"\$\s?[\d,]+"), ("days", r"\b\d+\s*(?:-|\s)?days?\b")):
        m = re.search(rx, text)
        if m:
            return kind, m.group(0).rstrip(".,")
    return None


class FakeBackend(Backend):
    name = "fake"

    def __init__(self, cfg: dict[str, Any] | None = None, handlers: dict[str, Handler] | None = None):
        cfg = cfg or {}
        self.seed = cfg.get("seed", 0)
        self.handlers: dict[str, Handler] = dict(handlers or {})
        self.batch_latency_s = float(cfg.get("batch_latency_s", 0.0))  # simulated, reported to the tracker
        self.tool_names_seen: dict[str, int] = {}
        # tests: force a stop_reason for calls with a given purpose (e.g. {"agent": "refusal"}); optionally only for
        # trial ids containing a substring (force_stop_reason_trial)
        self.force_stop: dict[str, str] = dict(cfg.get("force_stop_reason") or {})
        self.force_stop_trial: str = cfg.get("force_stop_reason_trial", "")

    def uniform(self, tags: dict[str, Any], key: str) -> float:
        return stable_uniform(self.seed, tags.get("trial", ""), key)

    # -- entry point
    def create(self, params: dict[str, Any], tags: dict[str, Any]) -> dict[str, Any]:
        content = self.respond(params, tags)
        in_tok = len(canonical({k: params.get(k) for k in ("system", "messages", "tools")})) // 4
        out_tok = max(1, len(canonical(content)) // 4)
        stop = self.force_stop.get(tags.get("purpose", ""))
        if stop and self.force_stop_trial not in str(tags.get("trial", "")):
            stop = None
        return make_message(content, params.get("model", "fake"), in_tok, out_tok, stop_reason=stop)

    def create_batch(self, items):
        out = super().create_batch(items)
        return out

    def respond(self, params: dict[str, Any], tags: dict[str, Any]) -> list[dict[str, Any]]:
        purpose = tags.get("purpose", "")
        if purpose in self.handlers:
            res = self.handlers[purpose](params, tags, self)
            if res is not None:
                return res
        tc = params.get("tool_choice") or {}
        if tc.get("type") == "tool":
            return [self._structured(params, tc["name"])]
        sysm = system_text(params)
        if "Memory Extractor" in sysm:
            return [{"type": "text", "text": json.dumps(self._mem0_extract(params))}]
        if purpose in ("usersim", "convgen_user", "convgen_agent"):
            return [{"type": "text", "text": self._scripted(params, tags)}]
        return [{"type": "text", "text": "OK."}]

    # -- scripted conversation lines
    @staticmethod
    def _scripted(params: dict[str, Any], tags: dict[str, Any]) -> str:
        script = tags.get("fake_script") or []
        msgs = params.get("messages", [])
        n_prior = sum(1 for m in msgs if m["role"] == "assistant")
        if len(msgs) == 1 and isinstance(msgs[0].get("content"), str) and '<turn role="' in msgs[0]["content"]:
            n_prior = msgs[0]["content"].count('<turn role="assistant">')   # flattened (subscription-style) request
        if n_prior < len(script):
            return script[n_prior]
        return "Thanks, that's all. ###STOP###" if tags.get("purpose") != "convgen_agent" else "You're welcome!"

    # -- Mem0 (additive extraction, mem0ai 2.x)
    @staticmethod
    def _mem0_extract(params: dict[str, Any]) -> dict[str, Any]:
        user = message_text(params["messages"][-1])
        m = re.search(r"## New Messages\n(.*?)\n\n## ", user, re.S)
        block = m.group(1) if m else user
        texts: list[str] = []
        try:
            msgs = json.loads(block)
            texts = [x.get("content", "") for x in msgs if x.get("role") == "user"]
        except (json.JSONDecodeError, AttributeError, TypeError):
            texts = user_turns(block)
        mems = []
        for t in texts:
            for s in fact_sentences(t):
                mems.append({"id": str(len(mems)), "text": f"User stated: {s}", "attributed_to": "user"})
        return {"memory": mems}

    # -- Graphiti (structured output through a forced tool)
    def _structured(self, params: dict[str, Any], name: str) -> dict[str, Any]:
        self.tool_names_seen[name] = self.tool_names_seen.get(name, 0) + 1
        tool = next((t for t in params.get("tools", []) if t.get("name") == name), {})
        schema = tool.get("input_schema", {})
        user = "\n".join(message_text(m) for m in params.get("messages", []))
        data = fill_schema(schema)
        current = self._between(user, "CURRENT_MESSAGE") or self._between(user, "CURRENT MESSAGE") or ""
        ref = re.search(r"\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})?",
                        self._between(user, "REFERENCE_TIME") or user)
        ref_time = ref.group(0) if ref else None   # a real model dates facts from the episode's reference time
        ids = sorted(set(CUST_ID.findall(current)))
        if name == "ExtractedEntities":
            names = ids + ["Acme"]
            data = {"extracted_entities": [{"name": n, "entity_type_id": 0, "episode_indices": [0]} for n in names]}
        elif name == "ExtractedEdges":
            src = ids[0] if ids else "Acme"
            edges = []
            for turn in user_turns(current):
                for s in fact_sentences(turn):
                    edges.append({"source_entity_name": src, "target_entity_name": "Acme", "relation_type": "STATED_TO",
                                  "fact": f"{src} stated: {s}", "valid_at": ref_time, "invalid_at": None, "episode_indices": [0]})
            data = {"edges": edges}
        elif name == "EdgeDuplicate":
            data = {"duplicate_facts": [], "contradicted_facts": self._contradictions(user)}
        elif name == "NodeResolutions":
            ents = re.findall(r'"id":\s*(\d+),\s*"name":\s*"([^"]*)"', self._between(user, "EXTRACTED ENTITIES")
                              or self._between(user, "ENTITIES") or "")
            data = {"entity_resolutions": [{"id": int(i), "name": n, "duplicate_candidate_id": -1} for i, n in ents]}
        elif name == "BatchEdgeTimestamps":
            n = len(re.findall(r'"fact"', self._between(user, "FACTS") or ""))
            data = {"timestamps": [{"valid_at": ref_time, "invalid_at": None} for _ in range(n)]}
        elif name == "EdgeTimestamps":
            data = {"valid_at": ref_time, "invalid_at": None}
        return {"type": "tool_use", "id": f"toolu_fake_{abs(hash(canonical(data))) % 10**12}", "name": name, "input": data}

    @staticmethod
    def _between(text: str, tag: str) -> str | None:
        m = re.search(rf"<{tag}>\s*(.*?)\s*</{tag}>", text, re.S)
        return m.group(1) if m else None

    def _contradictions(self, user: str) -> list[int]:
        new = self._between(user, "NEW FACT") or ""
        nk = value_kind(new)
        if not nk:
            return []
        old = (self._between(user, "EXISTING FACTS") or "") + "\n" + (self._between(user, "FACT INVALIDATION CANDIDATES") or "")
        out = []
        # the prompt lists facts as Python reprs ({'idx': 0, 'fact': '...'}) or JSON; accept both quote styles
        for idx, fact in re.findall(r'''['"]idx['"]:\s*(\d+),\s*['"]fact['"]:\s*['"](.*?)['"]\s*\}''', old):
            ok = value_kind(fact)
            if ok and ok[0] == nk[0] and ok[1] != nk[1]:
                out.append(int(idx))
        return out
