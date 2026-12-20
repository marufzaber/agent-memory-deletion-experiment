"""Interval estimates used by every experiment: Wilson score interval and Newcombe's hybrid score interval
for a difference of two independent proportions (method 10), plus Pocock repeated-CI z values."""
from __future__ import annotations

import math
from statistics import NormalDist


def z_for(alpha: float) -> float:
    return NormalDist().inv_cdf(1 - alpha / 2)


def wilson(k: int, n: int, alpha: float = 0.05) -> tuple[float, float, float]:
    """(rate, low, high). For n == 0 returns NaNs."""
    if n == 0:
        return math.nan, math.nan, math.nan
    z = z_for(alpha)
    p = k / n
    den = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return p, max(0.0, centre - half), min(1.0, centre + half)


def newcombe(k1: int, n1: int, k2: int, n2: int, alpha: float = 0.05) -> tuple[float, float, float]:
    """Risk difference p1 - p2 with Newcombe's hybrid score CI: (diff, low, high)."""
    if n1 == 0 or n2 == 0:
        return math.nan, math.nan, math.nan
    p1, l1, u1 = wilson(k1, n1, alpha)
    p2, l2, u2 = wilson(k2, n2, alpha)
    d = p1 - p2
    low = d - math.sqrt((p1 - l1) ** 2 + (u2 - p2) ** 2)
    high = d + math.sqrt((u1 - p1) ** 2 + (p2 - l2) ** 2)
    return d, low, high


#: Pocock two-look design, overall alpha 0.05: nominal two-sided alpha per look.
POCOCK_ALPHA_PER_LOOK = 0.0294
