"""Trial-runner base shared by every experiment.

It owns: the data directories, the cost meter, the LLM client, the store context, the simulated clock, the
results file (with resume), and the driver that advances step machines either interactively or in
batch-stepping mode (with a fallback to the standard API when batches are too slow).
Experiments subclass `ExperimentBase` and implement `plan()` and `run()`.
"""
from __future__ import annotations

import hashlib
import json
import random
import time
import traceback
from pathlib import Path
from typing import Any, Iterable

from .cost import CostMeter, FatalRunError, Prices
from .llm import BatchLatencyTracker, LLMClient, build_client
from .stores.base import StoreContext
from .world import EPOCH
from datetime import timedelta


def seed_for(*parts: Any) -> int:
    return int(hashlib.sha256("|".join(map(str, parts)).encode()).hexdigest()[:8], 16)


class Results:
    """Append-only JSONL of trial attempts. On resume a trial is skipped when its latest attempt succeeded or when
    it has already had `max_attempts` attempts (an errored trial is retried once by default, then stays an error
    and is counted per cell). `rows` holds the latest attempt of each trial."""

    def __init__(self, path: Path, max_attempts: int = 2):
        self.path = path
        self.max_attempts = max_attempts
        path.parent.mkdir(parents=True, exist_ok=True)
        self.attempts: dict[str, int] = {}
        self.latest: dict[str, dict[str, Any]] = {}
        if path.exists():
            for ln in path.read_text().splitlines():
                if ln.strip():
                    self._note(json.loads(ln))

    def _note(self, row: dict[str, Any]) -> None:
        tid = row["trial_id"]
        self.attempts[tid] = self.attempts.get(tid, 0) + 1
        row["attempt"] = self.attempts[tid]
        self.latest[tid] = row

    @property
    def rows(self) -> list[dict[str, Any]]:
        return list(self.latest.values())

    @property
    def done(self) -> set[str]:
        return {t for t, r in self.latest.items() if not r.get("error") or self.attempts[t] >= self.max_attempts}

    def add(self, row: dict[str, Any]) -> None:
        with self.path.open("a") as f:
            f.write(json.dumps(row, default=str) + "\n")
        self._note(row)

    def export(self) -> dict[str, Path]:
        import pandas as pd
        df = pd.DataFrame(self.rows)
        out = {"csv": self.path.with_suffix(".csv"), "parquet": self.path.with_suffix(".parquet")}
        flat = df.copy()
        for c in flat.columns:  # nested values as canonical JSON text (sorted keys), so CSV and Parquet agree and replay is byte-identical
            if flat[c].map(lambda v: isinstance(v, (list, dict))).any():
                flat[c] = flat[c].map(lambda v: json.dumps(v, default=str, sort_keys=True) if isinstance(v, (list, dict)) else v)
        flat.to_csv(out["csv"], index=False)
        flat.to_parquet(out["parquet"], index=False)
        return out


class ExperimentBase:
    name = "base"

    def __init__(self, cfg: dict[str, Any]):
        self.cfg = cfg
        self.seed = int(cfg.get("seed", 0))
        self.run_id = cfg.get("run_id", "run")
        self.data = Path(cfg.get("data_dir", "data"))
        self.run_dir = self.data / "runs" / self.name / self.run_id
        self.run_dir.mkdir(parents=True, exist_ok=True)
        # Every run, fake or paid, may reach only these hosts (and localhost); anything else raises.
        from . import netguard
        netguard.install(set(cfg.get("network_allowlist", ["qdrant", "neo4j", "postgres", "api.anthropic.com"])))
        llm_cfg = cfg["llm"]
        prices = Prices(cfg.get("prices", "config/prices.yaml"))
        cost = cfg.get("cost", {})
        self.meter = CostMeter(prices, self.data / "cost" / "ledger.jsonl", cap_usd=cost.get("cap_usd", 75.0),
                               run_cap_usd=cost.get("run_cap_usd"), run_id=self.run_id)
        self.llm: LLMClient = build_client(llm_cfg, self.meter, self.data / "raw" / "llm_calls" / f"{self.name}-{self.run_id}.jsonl",
                                           self.run_id, fake_factory=self.fake_backend if llm_cfg.get("backend") == "fake" else None)
        if llm_cfg.get("backend") == "replay" and getattr(self.llm.backend, "fallback", None) is not None:
            self.llm.backend.fallback = self.fake_backend()
        self.tags: dict[str, Any] = {}
        st = cfg.get("stores", {})
        self.ctx = StoreContext(llm=self.llm, tags=lambda: dict(self.tags), settings={
            "data_dir": str(self.data), **st}, day_iso=lambda d: (EPOCH + timedelta(days=d)).isoformat())
        self.results = Results(self.run_dir / "trials.jsonl", int(cfg.get("trial_attempts", 2)))
        batch = llm_cfg.get("batch", {})
        self.batch_enabled = bool(batch.get("enabled", False))
        self.latency = BatchLatencyTracker(float(batch.get("fallback_median_latency_s", 900)),
                                           int(batch.get("fallback_min_samples", 1)))

    # -- hooks for subclasses
    def fake_backend(self):
        from .fake_llm import FakeBackend
        return FakeBackend(self.cfg["llm"].get("fake", {}))

    def rng(self, *parts: Any) -> random.Random:
        return random.Random(seed_for(self.seed, *parts))

    # -- driving step machines
    def drive(self, machines: dict[str, Any], base_tags: dict[str, dict[str, Any]] | None = None) -> dict[str, dict[str, Any]]:
        """Advance every machine to completion. Returns per-machine status:
        {'mode': 'standard'|'batch'|'mixed', 'error': str|None}."""
        base_tags = base_tags or {}
        status = {k: {"modes": set(), "error": None} for k in machines}
        active = dict(machines)

        def fail(k: str, e: BaseException) -> None:
            status[k]["error"] = f"{type(e).__name__}: {e}"
            status[k]["traceback"] = traceback.format_exc(limit=5)
            active.pop(k, None)

        while active:
            use_batch = self.batch_enabled and not self.latency.too_slow() and len(active) > 1
            reqs = []
            for k, m in list(active.items()):
                try:
                    p = m.pending()
                except FatalRunError:
                    raise
                except Exception as e:  # noqa: BLE001 - a broken trial must not stop the run
                    fail(k, e)
                    continue
                if p is None:
                    active.pop(k)
                    continue
                reqs.append((k, p))
            if not reqs:
                break
            if use_batch:
                items = [(role, params, {**base_tags.get(k, {}), **tags, "trial": base_tags.get(k, {}).get("trial", k)})
                         for k, (role, params, tags) in reqs]
                resps, lat = self.llm.call_many(items)
                self.latency.add(lat if self.llm.backend.name != "fake" else getattr(self.llm.backend, "batch_latency_s", 0.0))
                for (k, _), r in zip(reqs, resps):
                    status[k]["modes"].add("batch")
                    if "error" in r:
                        fail(k, RuntimeError(str(r["error"])))
                        continue
                    try:
                        active[k].apply(r)
                    except Exception as e:  # noqa: BLE001
                        fail(k, e)
            else:
                for k, (role, params, tags) in reqs:
                    self.tags = {**base_tags.get(k, {}), "trial": base_tags.get(k, {}).get("trial", k)}
                    try:
                        r = self.llm.call(role, params, {**self.tags, **tags})
                        status[k]["modes"].add("standard")
                        active[k].apply(r)
                    except FatalRunError:
                        raise
                    except Exception as e:  # noqa: BLE001
                        fail(k, e)
        out = {}
        for k, s in status.items():
            modes = s["modes"]
            out[k] = {"api_mode": "mixed" if len(modes) > 1 else (next(iter(modes)) if modes else "none"),
                      "error": s["error"], "traceback": s.get("traceback")}
        return out

    def write_manifest(self) -> Path:
        """Run manifest (run_dir/manifest.json): config, role settings, package versions, and for every
        (backend, role, requested model, served model, CLI version) the number of calls, so subscription calls
        record the Claude Code CLI version and the model that actually served them."""
        from importlib import metadata
        pkgs = {}
        for name in ("anthropic", "mem0ai", "graphiti-core", "qdrant-client", "neo4j", "sentence-transformers",
                     "torch", "fastembed", "spacy"):
            try:
                pkgs[name] = metadata.version(name)
            except metadata.PackageNotFoundError:
                pkgs[name] = None
        served = []
        for key, n in sorted(self.llm.served.items()):
            backend, role, requested, model, cli = key.split("|")
            served.append({"backend": backend, "role": role, "requested_model": requested, "served_model": model,
                           "cli_version": cli or None, "calls": n})
        roles = {k: {f: v.get(f) for f in ("model", "backend", "effort", "thinking", "max_tokens", "flatten")}
                 for k, v in self.llm.roles.items()}
        man = {"run_id": self.run_id, "experiment": self.name, "mode": self.cfg["llm"].get("backend"),
               "response_source": self.llm.source, "model_swap": self.llm.model_swap, "roles": roles,
               "calls_served": served, "packages": pkgs, "seed": self.seed, "config": self.cfg,
               "spend_usd_this_process": self.meter.run_total}
        path = self.run_dir / "manifest.json"
        path.write_text(json.dumps(man, indent=1, default=str))
        return path

    def plan(self) -> Iterable[Any]:
        raise NotImplementedError

    def run(self) -> None:
        raise NotImplementedError
