"""Statistical testing, PAR-2 scoring, cactus curves, and amortization helpers."""

from __future__ import annotations

import math
from typing import Dict, List, Sequence, Tuple

import numpy as np
from scipy import stats


def bootstrap_ci(values: Sequence[float], stat: str = "median", n_boot: int = 2000, seed: int = 42) -> Tuple[float, float, float]:
    arr = np.asarray(values, dtype=np.float64)
    if len(arr) == 0:
        return (0.0, 0.0, 0.0)
    fn = np.median if stat == "median" else np.mean
    point = float(fn(arr))
    if len(arr) == 1:
        return (point, point, point)
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(arr), size=(n_boot, len(arr)))
    boots = fn(arr[idx], axis=1)
    return (point, float(np.quantile(boots, 0.025)), float(np.quantile(boots, 0.975)))


def wilson_ci(successes: int, total: int, z: float = 1.959963984540054) -> Tuple[float, float]:
    if total <= 0:
        return (0.0, 0.0)
    p = successes / total
    denom = 1.0 + z * z / total
    center = (p + z * z / (2.0 * total)) / denom
    half = z * math.sqrt((p * (1.0 - p) + z * z / (4.0 * total)) / total) / denom
    return (max(0.0, center - half), min(1.0, center + half))


def cliffs_delta(a: Sequence[float], b: Sequence[float]) -> Dict:
    x = np.asarray(a, dtype=np.float64)
    y = np.asarray(b, dtype=np.float64)
    if len(x) == 0 or len(y) == 0:
        return {"delta": 0.0, "magnitude": "negligible"}
    diff = x[:, None] - y[None, :]
    d = float((np.sum(diff > 0) - np.sum(diff < 0)) / diff.size)
    ad = abs(d)
    mag = "negligible" if ad < 0.147 else ("small" if ad < 0.33 else ("medium" if ad < 0.474 else "large"))
    return {"delta": round(d, 4), "magnitude": mag}


def wilcoxon_paired(a: Sequence[float], b: Sequence[float]) -> Dict:
    x = np.asarray(a, dtype=np.float64)
    y = np.asarray(b, dtype=np.float64)
    diffs = x - y
    cd = cliffs_delta(x, y)
    if np.allclose(diffs, 0.0):
        return {"statistic": 0.0, "p_value": 1.0, **cd}
    try:
        res = stats.wilcoxon(x, y, zero_method="wilcox", alternative="two-sided")
        return {"statistic": float(res.statistic), "p_value": float(res.pvalue), **cd}
    except ValueError:
        return {"statistic": 0.0, "p_value": 1.0, **cd}


def holm_bonferroni(p_values: Sequence[float]) -> List[float]:
    m = len(p_values)
    if m == 0:
        return []
    order = np.argsort(p_values)
    adj = [0.0] * m
    running = 0.0
    for rank, idx in enumerate(order):
        val = min(1.0, (m - rank) * float(p_values[idx]))
        running = max(running, val)
        adj[idx] = running
    return adj


def par2_score(times_s: Sequence[float], solved: Sequence[bool], t_cap: float) -> float:
    vals = [float(t) if (ok and t <= t_cap) else 2.0 * t_cap for t, ok in zip(times_s, solved)]
    return float(np.mean(vals)) if vals else 0.0


def par2_ci95_mean(times_s: Sequence[float], solved: Sequence[bool], t_cap: float, n_boot: int = 2000, seed: int = 42) -> Tuple[float, float, float]:
    """Bootstrap 95% CI strictly for the PAR-2 MEAN (never median!)."""
    pen = [float(t) if (ok and t <= t_cap) else 2.0 * t_cap for t, ok in zip(times_s, solved)]
    return bootstrap_ci(pen, stat="mean", n_boot=n_boot, seed=seed)


def summary_stats(values: Sequence[float], seed: int = 42) -> Dict:
    arr = np.asarray(values, dtype=np.float64)
    if len(arr) == 0:
        return {"n": 0, "mean": 0.0, "std": 0.0, "median": 0.0, "iqr": 0.0, "ci95_median": [0.0, 0.0], "ci95_mean": [0.0, 0.0]}
    med, ml, mh = bootstrap_ci(arr, "median", seed=seed)
    mn, nl, nh = bootstrap_ci(arr, "mean", seed=seed + 1)
    q25, q75 = np.quantile(arr, [0.25, 0.75])
    return {
        "n": int(len(arr)),
        "mean": round(mn, 5),
        "std": round(float(np.std(arr, ddof=1)) if len(arr) > 1 else 0.0, 5),
        "median": round(med, 5),
        "iqr": round(float(q75 - q25), 5),
        "min": round(float(np.min(arr)), 5),
        "max": round(float(np.max(arr)), 5),
        "ci95_median": [round(ml, 5), round(mh, 5)],
        "ci95_mean": [round(nl, 5), round(nh, 5)],
    }


def cactus_points(times_s: Sequence[float], solved: Sequence[bool], t_cap: float) -> List[List[float]]:
    ok_times = sorted(float(t) for t, ok in zip(times_s, solved) if ok and t <= t_cap)
    return [[i + 1, round(t, 6)] for i, t in enumerate(ok_times)]


def amortization_breakeven(offline_cost_s: float, baseline_par2: float, policy_par2: float) -> float | None:
    gain_per_inst = baseline_par2 - policy_par2
    if gain_per_inst <= 1e-9:
        return None
    return float(offline_cost_s / gain_per_inst)
