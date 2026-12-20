"""Cost meter with a hard cap. Prices come from a config file (config/prices.yaml), never from code.

The meter keeps an append-only ledger (JSONL) so the cap holds across runs and restarts:
total spend = sum of every ledger line, run spend = sum of the lines of this run_id. It refuses a call when
    spent + worst-case cost of the call > cap
so a call is never started if it could cross the cap. Thinking tokens are billed as output tokens
(Anthropic reports them inside usage.output_tokens), so they are counted as output here too.

Robustness:
- the ledger is re-read under an exclusive file lock before every check and every write, so several processes
  sharing one ledger see each other's spend;
- paid runs also take `paid-run.lock` (non-blocking): only one paid run at a time;
- when the true cost of a call is unknown (no usage in the response, or a timeout/connection error/5xx after which
  the request may have been processed), the worst-case reservation is booked as spent (`book_worst_case`).
"""
from __future__ import annotations

import fcntl
import json
import os
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

import yaml


class FatalRunError(RuntimeError):
    """Stops the whole run (not just one trial)."""


class CostCapReached(FatalRunError):
    pass


class UsageUnknown(FatalRunError):
    """A call's cost could not be read; its worst case was booked and the run stops."""


class PaidRunLocked(FatalRunError):
    pass


class Prices:
    def __init__(self, path: str | Path):
        data = yaml.safe_load(Path(path).read_text())
        self.models: dict[str, dict[str, Any]] = data["per_million_tokens"]
        self.batch_discount: float = float(data.get("batch_discount", 1.0))
        self.source = data.get("source", "")

    def for_model(self, model: str, total_input: int = 0) -> dict[str, float]:
        if model not in self.models:
            raise KeyError(f"no price for model {model!r} in prices file; add it before running")
        p = self.models[model]
        lc = p.get("long_context")
        if lc and total_input > int(lc["threshold_tokens"]):
            # every token of a prompt above the threshold is billed at the long-context rate
            f = float(lc["input"]) / float(p["input"])
            return {"input": float(lc["input"]), "output": float(lc["output"]),
                    "cache_read": float(p.get("cache_read", p["input"])) * f,
                    "cache_write_5m": float(p.get("cache_write_5m", p["input"])) * f}
        return p

    def cost(self, model: str, usage: dict[str, Any], batch: bool = False) -> float:
        inp = usage.get("input_tokens", 0) or 0
        out = usage.get("output_tokens", 0) or 0  # includes thinking tokens
        cr = usage.get("cache_read_input_tokens", 0) or 0
        cw = usage.get("cache_creation_input_tokens", 0) or 0
        p = self.for_model(model, inp + cr + cw)
        usd = (inp * p["input"] + out * p["output"] + cr * p.get("cache_read", p["input"])
               + cw * p.get("cache_write_5m", p["input"])) / 1e6
        return usd * (self.batch_discount if batch else 1.0)

    def worst_case(self, model: str, est_input_tokens: int, max_tokens: int, batch: bool = False) -> float:
        p = self.for_model(model, est_input_tokens)
        # worst case: every input token is a cache write (the most expensive input kind)
        inp_price = max(p["input"], p.get("cache_write_5m", p["input"]))
        usd = (est_input_tokens * inp_price + max_tokens * p["output"]) / 1e6
        return usd * (self.batch_discount if batch else 1.0)


class CostMeter:
    def __init__(self, prices: Prices, ledger_path: str | Path, cap_usd: float, run_cap_usd: float | None = None,
                 run_id: str = "run"):
        self.prices = prices
        self.cap = float(cap_usd)
        self.run_cap = float(run_cap_usd) if run_cap_usd is not None else None
        self.run_id = run_id
        self.ledger_path = Path(ledger_path)
        self.ledger_path.parent.mkdir(parents=True, exist_ok=True)
        self.lock_path = self.ledger_path.with_suffix(".lock")
        self._lock = threading.Lock()
        self.total = 0.0
        self.run_total = 0.0
        self._offset = 0
        self.reserved = 0.0
        self._paid_lock_fd: int | None = None
        with self._flock():
            self._refresh()

    # -- ledger I/O (call with the file lock held)
    @contextmanager
    def _flock(self) -> Iterator[None]:
        with self._lock, open(self.lock_path, "a") as lf:
            fcntl.flock(lf, fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(lf, fcntl.LOCK_UN)

    def _refresh(self) -> None:
        """Read ledger lines appended since the last read (by any process)."""
        if not self.ledger_path.exists():
            return
        with self.ledger_path.open("rb") as f:
            f.seek(self._offset)
            chunk = f.read()
        complete = chunk[:chunk.rfind(b"\n") + 1]
        self._offset += len(complete)
        for line in complete.decode().splitlines():
            if line.strip():
                rec = json.loads(line)
                self.total += rec["usd"]
                if rec.get("run") == self.run_id:
                    self.run_total += rec["usd"]

    def _append(self, rec: dict[str, Any]) -> None:
        with self.ledger_path.open("a") as f:
            f.write(json.dumps(rec) + "\n")
        self._refresh()

    def acquire_paid_run_lock(self) -> None:
        """Only one paid run at a time per ledger (reservations are per process)."""
        fd = os.open(self.ledger_path.with_name("paid-run.lock"), os.O_CREAT | os.O_RDWR, 0o644)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            os.close(fd)
            raise PaidRunLocked("another paid run holds data/cost/paid-run.lock; run one paid run at a time")
        os.ftruncate(fd, 0)
        os.write(fd, f"{os.getpid()} {self.run_id}\n".encode())
        self._paid_lock_fd = fd

    # -- metering
    def check(self, model: str, est_input_tokens: int, max_tokens: int, batch: bool = False) -> float:
        """Raise CostCapReached if the call could cross a cap; else reserve its worst case and return it."""
        wc = self.prices.worst_case(model, est_input_tokens, max_tokens, batch)
        with self._flock():
            self._refresh()
            if self.total + self.reserved + wc > self.cap:
                raise CostCapReached(f"cap {self.cap:.2f} USD: spent {self.total:.4f}, reserved {self.reserved:.4f}, "
                                     f"next call up to {wc:.4f}")
            if self.run_cap is not None and self.run_total + self.reserved + wc > self.run_cap:
                raise CostCapReached(f"run cap {self.run_cap:.2f} USD: run spent {self.run_total:.4f}")
            self.reserved += wc
        return wc

    def release(self, reserved: float) -> None:
        """The call was certainly not billed (e.g. a 4xx): drop its reservation."""
        with self._lock:
            self.reserved = max(0.0, self.reserved - reserved)

    def record(self, model: str, usage: dict[str, Any], batch: bool, reserved: float, call_id: str) -> float:
        usd = self.prices.cost(model, usage, batch)
        with self._flock():
            self.reserved = max(0.0, self.reserved - reserved)
            self._append({"ts": time.time(), "run": self.run_id, "call": call_id, "model": model, "usd": usd,
                          "batch": batch})
        return usd

    def book_worst_case(self, model: str, reserved: float, call_id: str, reason: str) -> float:
        """The call may have been billed but its usage is unknown: book the full reservation as spent."""
        with self._flock():
            self.reserved = max(0.0, self.reserved - reserved)
            self._append({"ts": time.time(), "run": self.run_id, "call": call_id, "model": model, "usd": reserved,
                          "worst_case": True, "reason": reason})
        return reserved

    def record_free(self, model: str, usage: dict[str, Any], call_id: str, source: str) -> None:
        """A call that costs nothing (subscription): a 0 USD ledger line with its token counts."""
        with self._flock():
            self._append({"ts": time.time(), "run": self.run_id, "call": call_id, "model": model, "usd": 0.0,
                          "source": source, "usage": {k: v for k, v in usage.items() if isinstance(v, int)}})
