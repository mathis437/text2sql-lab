"""Accuracy with Wilson intervals, exact McNemar, breakdowns."""
from __future__ import annotations

import math

import pandas as pd
from scipy.stats import binomtest


def wilson(k: int, n: int, z: float = 1.96):
    if n == 0:
        return (float("nan"),) * 3
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return p, c - h, c + h


def accuracy(df: pd.DataFrame):
    k = int((df.verdict == "correct").sum())
    return (k, len(df)) + wilson(k, len(df))


def breakdown(df: pd.DataFrame, by: str) -> pd.DataFrame:
    rows = []
    for key, d in df.groupby(by, sort=False):
        k, n, p, lo, hi = accuracy(d)
        rows.append((key, k, n, round(100 * p, 1), round(100 * lo, 1), round(100 * hi, 1)))
    return pd.DataFrame(rows, columns=[by, "correct", "n", "accuracy_%", "ci_low_%", "ci_high_%"])


def mcnemar_exact(a: pd.DataFrame, b: pd.DataFrame):
    """Paired exact test on correct/incorrect per question. Returns (a_only, b_only, p)."""
    m = a.set_index("id").verdict.eq("correct").to_frame("a").join(b.set_index("id").verdict.eq("correct").rename("b"))
    a_only = int((m.a & ~m.b).sum())
    b_only = int((~m.a & m.b).sum())
    n = a_only + b_only
    p = 1.0 if n == 0 else binomtest(a_only, n, 0.5).pvalue
    return a_only, b_only, float(p)
