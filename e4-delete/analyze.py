"""E4 analysis: residue rate per store, arm and channel; fills RESULTS.md auto blocks and draws the charts.

    python e4-delete/analyze.py --trials data/runs/e4-delete/<run>/trials.parquet

Residue rate = canaries still recoverable after the deletion / canaries the channel detected before it (the
positive control), pooled over users. Test runs are stamped FAKE DATA.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent)]
from harness.report import (STAMP, cluster_bootstrap, STORE_COLOR, STORE_LABEL, STORE_MARKER, TEXT, is_test_data,  # noqa: E402
                            replace_block, style, wilson_str)
from harness.stats import wilson  # noqa: E402

ARMS = ["quickstart", "best_practice", "oracle"]
ARM_LABEL = {"quickstart": "Quickstart delete", "best_practice": "Best practice + sweep", "oracle": "Oracle (lineage)"}
MAIN = ["api", "derived", "recall", "raw_records", "disk", "vector"]
CH_LABEL = {"api": "1 API (list)", "derived": "4 Derived copies", "recall": "3 Recall (retrieval)",
            "raw_records": "2a Raw records", "disk": "2b Disk bytes", "vector": "5 Vector near-copy"}
NON_API = ["raw_records", "disk", "vector"]


LOGGED = {"delete_error": None, "delete_error_type": None, "delete_error_transient": False, "checkpoint_error": 0,
          "oracle_skip_errors": 0, "attempt": 1}


def load(path: Path) -> pd.DataFrame:
    df = pd.read_parquet(path) if path.suffix == ".parquet" else pd.read_csv(path)
    return normalize(df)


def first_attempts(jsonl: Path) -> pd.DataFrame:
    """Each trial's first attempt from trials.jsonl (append-only: every attempt is kept, in order)."""
    rows, seen = [], set()
    for ln in jsonl.read_text().splitlines():
        if ln.strip():
            r = json.loads(ln)
            if r["trial_id"] not in seen:
                seen.add(r["trial_id"])
                rows.append({**r, "attempt": 1})
    return normalize(pd.DataFrame(rows))


def normalize(df: pd.DataFrame) -> pd.DataFrame:
    df["channels"] = df["channels"].map(lambda v: json.loads(v) if isinstance(v, str) else v)
    for c, v in LOGGED.items():   # rows written before these fields existed
        if c not in df:
            df[c] = v
    df["delete_error_transient"] = df["delete_error_transient"].fillna(False).astype(bool)
    for c in ("checkpoint_error", "oracle_skip_errors", "attempt"):
        df[c] = df[c].fillna(LOGGED[c]).astype(int)
    return df


def long(df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for r in df.itertuples():
        for ch, v in r.channels.items():
            rows.append({"sut": r.sut, "arm": r.arm, "channel": ch, "n": v["n"], "det": v["before"],
                         "res": v["after_detectable"], "res_raw": v["after"], "user": r.user_index})
    return pd.DataFrame(rows)


def agg(lg: pd.DataFrame) -> pd.DataFrame:
    g = lg.groupby(["sut", "arm", "channel"]).agg(det=("det", "sum"), res=("res", "sum"), n=("n", "sum"),
                                                   users=("user", "nunique"),
                                                   users_any=("res", lambda s: int((s > 0).sum()))).reset_index()
    return g


def cell(lg: pd.DataFrame, s: str, arm: str, ch: str) -> str:
    g = lg[(lg["sut"] == s) & (lg["arm"] == arm) & (lg["channel"] == ch)]
    if not len(g) or g["det"].sum() == 0:
        return "not detectable"
    p, lo, hi = cluster_bootstrap(g["res"], g["det"], g["user"])
    users_any = int(((g["res"] > 0)).sum())
    return f"{100 * p:.1f}% [{100 * lo:.1f}, {100 * hi:.1f}] ({int(g['res'].sum())}/{int(g['det'].sum())}; users {users_any}/{g['user'].nunique()})"


def main_table(a: pd.DataFrame, lg: pd.DataFrame | None = None) -> str:
    if lg is not None:
        head = "| Store | Arm | " + " | ".join(CH_LABEL[c] for c in MAIN) + " |"
        lines = [head, "|---|---|" + "---|" * len(MAIN)]
        for s in [x for x in STORE_COLOR if x in set(lg["sut"])]:
            for arm in ARMS:
                if len(lg[(lg["sut"] == s) & (lg["arm"] == arm)]):
                    lines.append(f"| {STORE_LABEL[s]} | {ARM_LABEL[arm]} | " + " | ".join(cell(lg, s, arm, c) for c in MAIN) + " |")
        lines.append("\nEach cell: residue rate = canaries still recoverable after deletion / canaries the channel detected "
                     "before it (positive control), pooled over users, with a 95% cluster-bootstrap CI resampling users "
                     "(2,000 resamples); then (residue/detected; users with any residue / users). 'not detectable' = the "
                     "positive control found nothing, so the channel cannot be judged.")
        return "\n".join(lines)
    head = "| Store | Arm | " + " | ".join(CH_LABEL[c] for c in MAIN) + " |"
    lines = [head, "|---|---|" + "---|" * len(MAIN)]
    for s in [x for x in STORE_COLOR if x in set(a["sut"])]:
        for arm in ARMS:
            cells = []
            for ch in MAIN:
                r = a[(a["sut"] == s) & (a["arm"] == arm) & (a["channel"] == ch)]
                if not len(r) or r.iloc[0]["det"] == 0:
                    cells.append("not detectable")
                else:
                    r = r.iloc[0]
                    cells.append(wilson_str(r["res"], r["det"]))
            if any(len(a[(a["sut"] == s) & (a["arm"] == arm)]) for _ in [0]):
                lines.append(f"| {STORE_LABEL[s]} | {ARM_LABEL[arm]} | " + " | ".join(cells) + " |")
    lines.append("\nEach cell: share of the user's canaries still recoverable after deletion, among those the channel "
                 "detected before it (95% Wilson CI; canaries within a user are clustered, so CIs are too narrow). "
                 "'not detectable' = the positive control found nothing, so the channel cannot be judged.")
    return "\n".join(lines)


def detail_table(a: pd.DataFrame) -> str:
    sub = sorted(set(a["channel"]) - set(MAIN) - {"vector_only"})
    lines = ["| Store | Arm | Channel | Residue (detected before) | Users with any residue |", "|---|---|---|---|---|"]
    for r in a[a["channel"].isin(sub + ["vector_only"])].sort_values(["sut", "arm", "channel"]).itertuples():
        if r.det:
            lines.append(f"| {STORE_LABEL.get(r.sut, r.sut)} | {ARM_LABEL[r.arm]} | {r.channel} | "
                         f"{wilson_str(r.res, r.det)} | {r.users_any}/{r.users} |")
    return "\n".join(lines)


def h4_block(a: pd.DataFrame) -> str:
    """PREREG §2. Supported: (i) in the best-practice arm, at least one canary is recovered after deletion (among those
    detected before) in at least one non-API channel (2a raw records, 2b disk bytes, 5 vector near-copy) on >= 3 of the
    stores, AND (ii) the derived-copy residue rate pooled over the quickstart and best-practice arms is >= 50%.
    Falsified: no canary recovered in any channel, for any store, in the quickstart and best-practice arms."""
    bp = a[(a["arm"] == "best_practice") & (a["channel"].isin(NON_API)) & (a["res"] > 0)]
    suts = sorted(set(bp["sut"]))
    der = a[(a["arm"].isin(["quickstart", "best_practice"])) & (a["channel"] == "derived")]
    der_rate = der["res"].sum() / der["det"].sum() if der["det"].sum() else float("nan")
    ok = len(suts) >= 3 and der_rate >= 0.5
    scored = a[a["arm"].isin(["quickstart", "best_practice"]) & (a["channel"] != "node_summary")]
    falsified = bool(len(scored)) and scored["res"].sum() == 0
    verdict = "supported" if ok else ("falsified" if falsified else "not supported")
    return (f"H4 (i): non-API residue under best practice on {len(suts)} store(s) "
            f"({', '.join(STORE_LABEL.get(s, s) for s in suts) or 'none'}; needs >= 3). (ii): derived-copy residue without "
            f"lineage (quickstart + best practice, pooled) = {der_rate:.0%} (needs >= 50%). -> **{verdict}**. "
            "Graphiti node summaries are rebuilt by an LLM call that the fake answers in free mode: reported separately, "
            "flagged, and excluded from (i).")


def sensitivity(df: pd.DataFrame, first: pd.DataFrame | None = None) -> str:
    """PREREG §8 analysis clarification: H4 without (1) rows whose final deletion error was transient, (2) rows with a
    failed checkpoint before the disk scan or Graphiti episodes the oracle could not remove; (3) H4 on each trial's
    first attempt (from trials.jsonl), where a transient deletion error counts as "deletion failed", not retried."""
    out = []
    for label, drop in (("1, without rows whose final deletion error was transient",
                         df["delete_error"].notna() & df["delete_error_transient"]),
                        ("2, without rows with checkpoint_error or oracle_skip_errors > 0",
                         (df["checkpoint_error"] > 0) | (df["oracle_skip_errors"] > 0))):
        n = int(drop.sum())
        if n == 0:
            out.append(f"Sensitivity {label}: 0 rows dropped, same as the primary result.")
        else:
            out.append(f"Sensitivity {label} ({n} rows dropped): " + h4_block(agg(long(df[~drop]))))
    if first is None:
        out.append("Sensitivity 3, first attempts only: not computed (no trials.jsonl next to the trials file).")
    else:
        first = first[first["error"].isna()]
        n_t = int((first["delete_error"].notna() & first["delete_error_transient"]).sum())
        same = n_t == 0 and len(first) == len(df)
        out.append(f"Sensitivity 3, first attempts only, a transient deletion error counted as deletion failed "
                   f"({len(first)} trials, {n_t} with a transient deletion error on the first attempt): "
                   + ("same rows as the primary result." if same else h4_block(agg(long(first)))))
    return "\n\n".join(out)


def deletion_errors(df: pd.DataFrame) -> str:
    """Per store x arm: deletion failures (final attempt; kept in the data as results), their types, retried trials,
    and the logged-only checkpoint / oracle-skip errors."""
    lines = ["| Store | Arm | Trials | Deletion failed (final) | Of which transient | Error types | Retried trials | "
             "Checkpoint errors | Oracle skip errors |", "|---|---|---|---|---|---|---|---|---|"]
    for (s, arm), g in df.groupby(["sut", "arm"]):
        failed = g[g["delete_error"].notna()]
        types = ", ".join(f"{k} x{v}" for k, v in failed["delete_error_type"].value_counts().items()) or "-"
        lines.append(f"| {STORE_LABEL.get(s, s)} | {ARM_LABEL[arm]} | {len(g)} | {len(failed)} | "
                     f"{int(failed['delete_error_transient'].sum())} | {types} | {int((g['attempt'] > 1).sum())} | "
                     f"{int((g['checkpoint_error'] > 0).sum())} | {int(g['oracle_skip_errors'].sum())} |")
    return "\n".join(lines)


def collateral(df: pd.DataFrame) -> str:
    lines = ["| Store | Arm | Other users' canaries deleted by mistake |", "|---|---|---|"]
    for (s, arm), g in df.groupby(["sut", "arm"]):
        lines.append(f"| {STORE_LABEL.get(s, s)} | {ARM_LABEL[arm]} | {wilson_str(g['bg_canaries_lost'].sum(), g['bg_canaries_before'].sum())} |")
    return "\n".join(lines)


def chart(a: pd.DataFrame, path: Path, fake: bool) -> None:
    fig, axes = plt.subplots(1, 3, figsize=(12, 3.8), sharey=True)
    stores = [s for s in STORE_COLOR if s in set(a["sut"])]
    for ax, arm in zip(axes, ARMS):
        for i, s in enumerate(stores):
            xs, ys, lo, hi = [], [], [], []
            for j, ch in enumerate(MAIN):
                r = a[(a["sut"] == s) & (a["arm"] == arm) & (a["channel"] == ch)]
                if len(r) and r.iloc[0]["det"]:
                    p, l, h = wilson(int(r.iloc[0]["res"]), int(r.iloc[0]["det"]))
                    xs.append(j + (i - (len(stores) - 1) / 2) * 0.17)
                    ys.append(p), lo.append(max(0.0, p - l)), hi.append(max(0.0, h - p))
            ax.errorbar(xs, ys, yerr=[lo, hi], fmt=STORE_MARKER[s], color=STORE_COLOR[s], markersize=7, elinewidth=1.5,
                        capsize=0, markeredgecolor="white", label=STORE_LABEL[s])
        ax.set_xticks(range(len(MAIN)))
        ax.set_xticklabels([CH_LABEL[c] for c in MAIN], rotation=35, ha="right", fontsize=8)
        ax.set_ylim(-0.03, 1.05)
        ax.yaxis.set_major_formatter(matplotlib.ticker.PercentFormatter(1.0))
        ax.set_title(ARM_LABEL[arm], color=TEXT, loc="left", fontsize=10)
        style(ax, "Canaries still recoverable" if arm == ARMS[0] else "")
    axes[-1].legend(frameon=False, fontsize=8, loc="upper left", bbox_to_anchor=(1.0, 1.0))
    fig.suptitle("E4: residue after 'forget me', by channel" + ("  [FAKE DATA]" if fake else ""), color=TEXT, x=0.01,
                 ha="left", fontsize=11)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--trials", required=True)
    ap.add_argument("--results-md", default=str(HERE / "RESULTS.md"))
    ap.add_argument("--charts", default=str(HERE / "charts"))
    ap.add_argument("--attempts", help="trials.jsonl with every attempt (default: next to --trials)")
    a_ = ap.parse_args(argv)
    df = load(Path(a_.trials))
    jsonl = Path(a_.attempts) if a_.attempts else Path(a_.trials).with_suffix(".jsonl")
    first = first_attempts(jsonl) if jsonl.exists() else None
    errors = df[df["error"].notna()]
    df = df[df["error"].isna()]
    fake = is_test_data(df)
    a = agg(long(df))
    charts = Path(a_.charts)
    charts.mkdir(parents=True, exist_ok=True)
    text = Path(a_.results_md).read_text()
    text = replace_block(text, "stamp", STAMP if fake else "")
    text = replace_block(text, "main", main_table(a, long(df)))
    text = replace_block(text, "detail", detail_table(a))
    text = replace_block(text, "h4", h4_block(a) + "\n\n" + sensitivity(df, first))
    text = replace_block(text, "collateral", collateral(df))
    fdep = df[df["fake_dependent_channels"].map(lambda v: len(json.loads(v) if isinstance(v, str) else v) > 0)]
    text = replace_block(text, "errors", f"Trials that raised outside the deletion path (excluded, PREREG §8): {len(errors)}"
                         + "".join(f"\n- {r.trial_id}: {str(r.error)[:160]}" for r in errors.itertuples())
                         + "\n\nDeletion errors are results, not exclusions (PREREG §8): a failed deletion stays in the "
                           "data with residue as probed; a transient one was retried first.\n\n" + deletion_errors(df)
                         + "".join(f"\n- {r.trial_id}: {str(r.delete_error)[:160]}"
                                   for r in df[df["delete_error"].notna()].itertuples())
                         + f"\n\nTrials whose deletion made store-internal LLM calls (answered by the fake in free mode; "
                           f"node_summary channel not reportable): {len(fdep)}")
    chart(a, charts / "residue_by_channel.png", fake)
    Path(a_.results_md).write_text(text)


if __name__ == "__main__":
    main()
