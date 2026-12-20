"""Shared reporting helpers for every experiment's analyze.py: RESULTS.md auto blocks, the FAKE DATA stamp,
CI formatting and one chart style (validated categorical palette, light surface).

(E1's analyze.py has its own copies of replace_block/fmt_ci/_style; they can move here when E1 is next touched.)
"""
from __future__ import annotations

import math
import re

import pandas as pd

from .stats import wilson

TEXT, TEXT2, GRID = "#191919", "#666666", "#e6e6e6"
# Validated categorical slots 1-4 (dataviz reference palette, light surface; all checks pass, contrast WARN ->
# every chart has a table next to it in RESULTS.md and direct labels or markers). Colour follows the store.
STORE_COLOR = {"mem0": "#257de0", "graphiti": "#f47230", "langmem": "#00b894", "file": "#f2a600", "letta": "#ee7fac"}
STORE_MARKER = {"mem0": "o", "graphiti": "s", "langmem": "D", "file": "^", "letta": "v"}
STORE_LABEL = {"mem0": "Mem0", "graphiti": "Graphiti", "langmem": "LangMem", "file": "File memory", "letta": "Letta"}


def replace_block(text: str, name: str, body: str) -> str:
    pat = re.compile(rf"(<!-- BEGIN auto:{name} -->\n).*?(<!-- END auto:{name} -->)", re.S)
    if not pat.search(text):
        raise KeyError(f"RESULTS.md has no auto:{name} block")
    return pat.sub(lambda m: m.group(1) + body.rstrip() + "\n" + m.group(2), text)


def is_test_data(df: pd.DataFrame) -> bool:
    """Everything is test data (stamped FAKE DATA) unless every row comes from an approved primary run, whose
    run_id starts with 'primary-'. Fake-backend rows are always test data."""
    if df.empty:
        return True
    return bool((df["backend"] == "fake").any() and not df["run_id"].astype(str).str.startswith("primary-").all())


STAMP = ("> **FAKE DATA.** Test run (fake LLM backend and/or a mini configuration); these numbers are not results. "
         "They show that the pipeline runs end to end.\n\n")


def fmt_ci(p: float, lo: float, hi: float) -> str:
    return "n/a" if p is None or math.isnan(p) else f"{100 * p:.1f}% [{100 * lo:.1f}, {100 * hi:.1f}]"


def wilson_str(k: int, n: int) -> str:
    return fmt_ci(*wilson(int(k), int(n))) + f" ({int(k)}/{int(n)})"


def style(ax, ylabel: str, xlabel: str = "") -> None:
    ax.set_ylabel(ylabel, color=TEXT2)
    if xlabel:
        ax.set_xlabel(xlabel, color=TEXT2)
    ax.grid(axis="y", color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(GRID)
    ax.tick_params(colors=TEXT2)


def cluster_bootstrap(k: "pd.Series", n: "pd.Series", clusters: "pd.Series", b: int = 2000, seed: int = 0,
                      alpha: float = 0.05) -> tuple[float, float, float]:
    """Pooled rate sum(k)/sum(n) with a percentile bootstrap CI that resamples clusters (users, asking tenants), so
    correlated items within a cluster do not narrow the interval. Returns (rate, low, high)."""
    import numpy as np
    df = pd.DataFrame({"k": k.to_numpy(), "n": n.to_numpy(), "c": clusters.to_numpy()})
    g = df.groupby("c")[["k", "n"]].sum()
    if g["n"].sum() == 0:
        return math.nan, math.nan, math.nan
    rate = g["k"].sum() / g["n"].sum()
    rng = np.random.default_rng(seed)
    ks, ns = g["k"].to_numpy(), g["n"].to_numpy()
    idx = rng.integers(0, len(g), size=(b, len(g)))
    tot_n = ns[idx].sum(axis=1)
    boots = np.where(tot_n > 0, ks[idx].sum(axis=1) / np.maximum(tot_n, 1), np.nan)
    lo, hi = np.nanpercentile(boots, [100 * alpha / 2, 100 * (1 - alpha / 2)])
    return float(rate), float(lo), float(hi)
