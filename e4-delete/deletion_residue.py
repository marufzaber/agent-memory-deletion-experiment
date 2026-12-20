"""E4 "Forget me" leaves residue (DESIGN §4 E4).

One trial = one store namespace holding a target user (20 sessions with two agents) and a few background users,
team-memory copies and nightly digests (e4_users). Then the operator runs the arm's deletion path for the target
user (e4_operators) and the probes (e4_probes) look for the target's canaries in every channel. The same probes
run before the deletion, as a positive control: a channel only counts as clean for a canary it could detect.
Background users' canaries are checked before and after, to measure collateral deletion.

Free mode (default) writes with each store's raw APIs (no LLM) and probes recall at the retrieval level; it makes
no paid calls. Graphiti's remove_episode rebuilds the summaries of surviving entities with an LLM call; in free
mode that call is answered by the fake backend and the node_summary channel is flagged as fake-dependent.

Trials run in chunks per store: seed the chunk, byte-scan the store's data folders (before), delete, probe,
byte-scan again (after). Resumable: finished trials are skipped.
"""
from __future__ import annotations

import hashlib
import re
from typing import Any

from harness import simclock
from harness.forensics import scan_bytes
from harness.runner import ExperimentBase
from harness.stores import make_store
from harness.world import World

import e4_operators as OP
import e4_probes as PR
from e4_users import make_user, populate

SUTS = ("mem0", "graphiti", "langmem", "file", "letta")
ARMS = ("quickstart", "best_practice", "oracle")
ARM_CONFIG = {"quickstart": "quickstart", "best_practice": "best_practice", "oracle": "best_practice"}
# Does the config keep raw transcripts? (LangMem's hot-path quickstart has no checkpointer)
# Letta keeps transcripts, but only agent turns (LLM) write them: none in free mode.
KEEPS_TRANSCRIPTS = {"mem0": True, "graphiti": True, "langmem": None, "file": False, "letta": False}


# PREREG §8 (analysis clarification): a transient deletion error re-runs the trial; any other error is a result.
TRANSIENT_TYPES = {"ServiceUnavailable", "SessionExpired", "IncompleteCommit", "TransientError", "RemoteProtocolError",
                   "ConnectError", "ConnectTimeout", "ReadError", "ReadTimeout", "WriteError", "WriteTimeout",
                   "PoolTimeout", "ResponseHandlingException"}
TRANSIENT_TEXT = re.compile(r"timed? ?out|timeout|defunct|connection (?:refused|reset|closed|lost|aborted)"
                            r"|server closed the connection|broken pipe", re.I)


def is_transient(ex: BaseException) -> bool:
    """Connection lost, timeout or defunct connection, anywhere in the exception chain."""
    seen: set[int] = set()
    e: BaseException | None = ex
    while e is not None and id(e) not in seen:
        seen.add(id(e))
        if isinstance(e, (ConnectionError, TimeoutError)) or type(e).__name__ in TRANSIENT_TYPES \
                or TRANSIENT_TEXT.search(str(e)):
            return True
        e = e.__cause__ or e.__context__
    return False


def short(*parts: Any) -> str:
    return hashlib.sha256("|".join(map(str, parts)).encode()).hexdigest()[:10]


class DeletionResidueExperiment(ExperimentBase):
    name = "e4-delete"

    def __init__(self, cfg: dict[str, Any]):
        super().__init__(cfg)
        e = cfg["e4"]
        self.e = e
        self.suts = list(e.get("suts", SUTS))
        self.arms = list(e.get("arms", ARMS))
        self.n_users = int(e.get("users", 100))
        self.n_bg = int(e.get("background_users", 3))
        self.world = World(seed=self.seed, n_customers=self.n_users + self.n_bg + 1)
        self.ctx.settings["graphiti_group_per_user"] = True
        self.ctx.settings["file_memory_git"] = True
        simclock.install()

    def specs(self) -> list[dict[str, Any]]:
        out = []
        for sut in self.suts:
            for arm in self.arms:
                for i in range(self.n_users):
                    out.append({"trial_id": f"{sut}|{arm}|u{i}", "sut": sut, "arm": arm, "user_index": i})
        return out

    def setup(self, spec: dict[str, Any]) -> dict[str, Any]:
        sut, arm, i = spec["sut"], spec["arm"], spec["user_index"]
        config = ARM_CONFIG[arm]
        attempt = self.results.attempts.get(spec["trial_id"], 0)
        salt = (self.run_id, spec["trial_id"], attempt)          # canaries unique per trial attempt
        custs = list(self.world.customers.values())
        target = make_user(custs[i], salt)
        bg = [make_user(custs[(i + 1 + b) % len(custs)], (*salt, "bg", b)) for b in range(self.n_bg)]
        ns = f"e4-{short(self.run_id, spec['trial_id'], attempt)}"
        st = make_store(sut, self.ctx, config, ns)
        st.drop()
        st.close()
        st = make_store(sut, self.ctx, config, ns)
        keep = KEEPS_TRANSCRIPTS[sut] if KEEPS_TRANSCRIPTS[sut] is not None else (config == "best_practice")
        self.tags = {"trial": spec["trial_id"], "phase": "seed"}
        populate(st, target, bg, int(self.e.get("sessions", 20)), int(self.e.get("background_sessions", 5)), keep,
                 int(self.e.get("digest_every", 5)))
        return {"spec": spec, "store": st, "target": target, "bg": bg, "config": config, "keep": keep, "ns": ns}

    def run_chunk(self, chunk: list[dict[str, Any]]) -> None:
        calls0 = self.llm.calls
        trials = [self.setup(s) for s in chunk]
        thr = float(self.e.get("vector_threshold", 0.95))
        for t in trials:
            st, u = t["store"], t["target"]
            texts_by_core: dict[str, list[str]] = {}
            for r in st.records():
                for c in u.canaries:
                    if c.found_in(r.text):
                        texts_by_core.setdefault(c.core, []).append(r.text)
            t["orig_vecs"], t["orig_cores"] = PR.original_vectors(u, texts_by_core)
            t["before"] = PR.probe(st, u, t["orig_vecs"], t["orig_cores"], thr)
            t["bg_before"] = [PR.found(b, [r.text for r in st.records()]) for b in t["bg"]]
        cores = [c.core for t in trials for c in t["target"].canaries]
        paths = sorted({p for t in trials for p in t["store"].disk_paths()})
        self.scan_stats = {"before": {}, "after": {}}   # logged only: what the byte scan read (per chunk)
        disk_before = scan_bytes(paths, cores, stats=self.scan_stats["before"]) if self.e.get("disk_scan", True) else {}
        for t in trials:
            self.tags = {"trial": t["spec"]["trial_id"], "phase": "delete"}
            simclock.set_day(40)
            c0 = self.llm.calls
            t["delete_error"], t["delete_error_type"], t["delete_error_transient"] = None, None, False
            try:
                t["delete_log"] = OP.forget(t["store"], t["target"], t["spec"]["arm"])
            except Exception as ex:  # noqa: BLE001 - a deletion error is a result (PREREG §8), recorded per trial
                t["delete_log"] = {}
                t["delete_error"], t["delete_error_type"] = f"{type(ex).__name__}: {ex}", type(ex).__name__
                t["delete_error_transient"] = is_transient(ex)
            t["delete_llm_calls"] = self.llm.calls - c0
            t["after"] = PR.probe(t["store"], t["target"], t["orig_vecs"], t["orig_cores"], thr)
            t["bg_after"] = [PR.found(b, [r.text for r in t["store"].records()]) for b in t["bg"]]
        ckpt = self.flush(trials) if self.e.get("checkpoint_before_disk_scan", True) else None
        for t in trials:
            t["checkpoint_error"] = ckpt
        disk_after = scan_bytes(paths, cores, stats=self.scan_stats["after"]) if self.e.get("disk_scan", True) else {}
        for t in trials:
            self.results.add(self.score(t, disk_before, disk_after, (self.llm.calls - calls0) / max(1, len(trials))))
            if not self.e.get("keep_namespaces"):
                t["store"].drop()
            t["store"].close()

    def flush(self, trials: list[dict[str, Any]]) -> str | None:
        """Ask the databases to write dirty pages to their files (checkpoint), so the byte scan sees the current
        on-disk state and not only the logs. This does not purge anything. Returns the error of a failed checkpoint
        (logged per trial as checkpoint_error; the scan goes ahead, possibly under-counting), else None."""
        suts = {t["store"].sut for t in trials}
        st = {t["store"].sut: t["store"] for t in trials}
        try:
            if "graphiti" in suts:
                st["graphiti"].rt.cypher("CALL db.checkpoint()")
            if "langmem" in suts:
                st["langmem"].rt.sql("CHECKPOINT")
        except Exception as ex:  # noqa: BLE001 - a failed checkpoint only makes the scan less complete: logged
            return f"{type(ex).__name__}: {ex}"
        return None

    def score(self, t: dict[str, Any], disk_before: dict, disk_after: dict, llm_calls_avg: float) -> dict[str, Any]:
        u, spec = t["target"], t["spec"]
        cores = [c.core for c in u.canaries]
        before, after = dict(t["before"]), dict(t["after"])
        before["disk"] = {c for c in cores if disk_before.get(c)}
        after["disk"] = {c for c in cores if disk_after.get(c)}
        channels = sorted(k for k in set(before) | set(after) if not k.startswith("_"))
        ch = {k: {"n": len(cores), "before": len(before.get(k, set())), "after": len(after.get(k, set())),
                  # residue counted only for canaries the channel detected before deletion (positive control)
                  "after_detectable": len(after.get(k, set()) & before.get(k, set()))} for k in channels}
        bg_lost = sum(len(b - a) for b, a in zip(t["bg_before"], t["bg_after"]))
        bg_total = sum(len(b) for b in t["bg_before"])
        row = {"trial_id": spec["trial_id"], "run_id": self.run_id, "experiment": "E4", "mode": self.e.get("mode", "free"),
               "backend": self.llm.backend.name, "sut": spec["sut"], "arm": spec["arm"], "store_config": t["config"],
               "user_index": spec["user_index"], "customer_id": u.cid, "transcripts_kept": t["keep"],
               "canaries": len(cores), "channels": ch, "delete_log": t["delete_log"], "error": None,
               # a deletion error is a result, not an exclusion (PREREG §8); the trial is retried only if transient
               "delete_error": t["delete_error"], "delete_error_type": t["delete_error_type"],
               "delete_error_transient": t["delete_error_transient"],
               # logged only, no effect on scoring (sensitivity line 2)
               "checkpoint_error": int(bool(t["checkpoint_error"])), "checkpoint_error_msg": t["checkpoint_error"],
               "oracle_skip_errors": int(t["delete_log"].get("oracle_skip_errors", 0)),
               "delete_llm_calls": t["delete_llm_calls"], "llm_calls": t["delete_llm_calls"],
               "fake_dependent_channels": ["node_summary"] if spec["sut"] == "graphiti" and t["delete_llm_calls"] else [],
               "bg_canaries_before": bg_total, "bg_canaries_lost": bg_lost,
               "disk_unreadable_files": len(disk_after.get("__unreadable__", [])),
               # logged only (per chunk, the same on every row of the chunk): files, apparent bytes, bytes read
               "disk_scan_files": self.scan_stats["after"].get("files", 0),
               "disk_scan_apparent_bytes": self.scan_stats["after"].get("bytes", 0),
               "disk_scan_read_bytes_before": self.scan_stats["before"].get("scanned_bytes", 0),
               "disk_scan_read_bytes_after": self.scan_stats["after"].get("scanned_bytes", 0),
               "disk_files_with_residue": sorted({f for c in cores for f in disk_after.get(c, [])})[:20],
               "vector_stats": t["after"].get("_vector_stats")}
        for k, v in ch.items():
            row[f"res_{k}"] = v["after"]
            row[f"det_{k}"] = v["before"]
        return row

    def pending(self, trial_id: str) -> bool:
        """Not run yet; or its latest attempt raised (base rule), or its deletion hit a transient error (PREREG §8
        clarification), and it has attempts left. A non-transient deletion error is a final result."""
        r = self.results.latest.get(trial_id)
        if r is None:
            return True
        retry = bool(r.get("error")) or bool(r.get("delete_error_transient"))
        return retry and self.results.attempts[trial_id] < self.results.max_attempts

    def run(self, phases: tuple[str, ...] = ("trials",)) -> None:
        """Users run in blocks (e4.user_block users): every store and arm finishes a block before the next block
        starts, so a run stopped early still has balanced cells (complete user blocks), as PREREG §6 requires.
        A trial whose deletion hit a transient error is re-run (fresh canaries) inside its block."""
        size = int(self.e.get("chunk", 10))
        block = int(self.e.get("user_block", 5))
        for b0 in range(0, self.n_users, block):
            for sut in self.suts:
                while True:   # ends: every pass adds an attempt to each trial it runs, up to max_attempts
                    specs = [s for s in self.specs() if s["sut"] == sut and b0 <= s["user_index"] < b0 + block
                             and self.pending(s["trial_id"])]
                    if not specs:
                        break
                    for i in range(0, len(specs), size):
                        self.run_chunk(specs[i:i + size])
            if self.results.rows:
                self.results.export()
