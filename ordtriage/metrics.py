"""Metrics + statistics. Accuracy is reported but is NEVER the headline on imbalanced data."""
from __future__ import annotations
from typing import Callable
import numpy as np
from scipy import stats
from sklearn.metrics import (accuracy_score, cohen_kappa_score, f1_score,
                             matthews_corrcoef, recall_score)


def nominal_metrics(y_true, y_pred) -> dict:
    y_true, y_pred = np.asarray(y_true), np.asarray(y_pred)
    return {"accuracy": float(accuracy_score(y_true, y_pred)),
            "macro_f1": float(f1_score(y_true, y_pred, average="macro", zero_division=0)),
            "weighted_f1": float(f1_score(y_true, y_pred, average="weighted", zero_division=0)),
            "mcc": float(matthews_corrcoef(y_true, y_pred))}


def ordinal_metrics(y_true, y_pred, labels=(0, 1, 2)) -> dict:
    y_true, y_pred = np.asarray(y_true), np.asarray(y_pred)
    m = nominal_metrics(y_true, y_pred)
    m["qwk"] = float(cohen_kappa_score(y_true, y_pred, weights="quadratic", labels=list(labels)))
    m["mae"] = float(np.abs(y_true - y_pred).mean())
    rec = recall_score(y_true, y_pred, labels=list(labels), average=None, zero_division=0)
    m["per_class_recall"] = {int(l): float(r) for l, r in zip(labels, rec)}
    return m


def bootstrap_ci(y_true, y_pred, metric: Callable, n_boot: int = 1000, seed: int = 0,
                 alpha: float = 0.05) -> tuple[float, float, float]:
    y_true, y_pred = np.asarray(y_true), np.asarray(y_pred)
    rng = np.random.default_rng(seed)
    n = len(y_true)
    vals = np.empty(n_boot)
    for b in range(n_boot):
        idx = rng.integers(0, n, n)
        vals[b] = metric(y_true[idx], y_pred[idx])
    lo, hi = np.quantile(vals, [alpha / 2, 1 - alpha / 2])
    return float(metric(y_true, y_pred)), float(lo), float(hi)


def paired_bootstrap_diff(y_true, pred_a, pred_b, metric: Callable, n_boot: int = 1000,
                          seed: int = 0) -> dict:
    """Difference metric(A)-metric(B) on identical rows. p = two-sided bootstrap p-value."""
    y_true, pa, pb = map(np.asarray, (y_true, pred_a, pred_b))
    assert len(y_true) == len(pa) == len(pb), "predictions must cover identical rows"
    rng = np.random.default_rng(seed)
    n = len(y_true)
    d = np.empty(n_boot)
    for b in range(n_boot):
        i = rng.integers(0, n, n)
        d[b] = metric(y_true[i], pa[i]) - metric(y_true[i], pb[i])
    obs = metric(y_true, pa) - metric(y_true, pb)
    p = 2 * min((d <= 0).mean(), (d >= 0).mean())
    lo, hi = np.quantile(d, [0.025, 0.975])
    return {"diff": float(obs), "ci_low": float(lo), "ci_high": float(hi), "p": float(min(1.0, max(p, 1 / n_boot)))}


def cliffs_delta(a, b) -> float:
    a, b = np.asarray(a, float), np.asarray(b, float)
    gt = sum((x > b).sum() for x in a)
    lt = sum((x < b).sum() for x in a)
    return float((gt - lt) / (len(a) * len(b)))


def wilcoxon_over_seeds(a, b) -> dict:
    """Paired Wilcoxon over per-seed scores (needs >=6 seeds for p<0.05 to be reachable)."""
    a, b = np.asarray(a, float), np.asarray(b, float)
    if np.allclose(a, b):
        return {"statistic": 0.0, "p": 1.0, "cliffs_delta": 0.0}
    r = stats.wilcoxon(a, b)
    return {"statistic": float(r.statistic), "p": float(r.pvalue), "cliffs_delta": cliffs_delta(a, b)}


def summarize(metric_fn: Callable, y_true, y_pred, n_boot: int = 1000, seed: int = 0) -> dict:
    est, lo, hi = bootstrap_ci(y_true, y_pred, metric_fn, n_boot, seed)
    return {"estimate": est, "ci95": [lo, hi]}


# ---------------------------------------------------------------- fast (confusion-matrix) versions
def confusion(y, p, k: int = 3) -> np.ndarray:
    y, p = np.asarray(y, dtype=np.int64), np.asarray(p, dtype=np.int64)
    return np.bincount(k * y + p, minlength=k * k).reshape(k, k)


def from_cm(cm: np.ndarray) -> dict:
    k, n = cm.shape[0], cm.sum()
    tp, pred, true = np.diag(cm).astype(float), cm.sum(0).astype(float), cm.sum(1).astype(float)
    prec = np.divide(tp, pred, out=np.zeros(k), where=pred > 0)
    rec = np.divide(tp, true, out=np.zeros(k), where=true > 0)
    f1 = np.divide(2 * prec * rec, prec + rec, out=np.zeros(k), where=(prec + rec) > 0)
    d = np.abs(np.arange(k)[:, None] - np.arange(k)[None, :])
    w = d ** 2 / (k - 1) ** 2
    exp = np.outer(true, pred) / n
    den = (w * exp).sum()
    return {"accuracy": float(tp.sum() / n), "macro_f1": float(f1.mean()),
            "qwk": float(1 - (w * cm).sum() / den) if den > 0 else 0.0,
            "mae": float((cm * d).sum() / n), "recall": rec.tolist(), "f1": f1.tolist()}


def fast_metrics(y, p, k: int = 3) -> dict:
    return from_cm(confusion(y, p, k))


def fast_bootstrap(y, p, n_boot: int = 1000, seed: int = 0, k: int = 3,
                   keys=("macro_f1", "qwk", "mae", "accuracy")) -> dict:
    y, p = np.asarray(y), np.asarray(p)
    rng, n = np.random.default_rng(seed), len(y)
    draws = {q: np.empty(n_boot) for q in keys}
    for b in range(n_boot):
        i = rng.integers(0, n, n)
        m = from_cm(confusion(y[i], p[i], k))
        for q in keys:
            draws[q][b] = m[q]
    pt = fast_metrics(y, p, k)
    return {q: {"estimate": pt[q], "ci95": [float(np.quantile(draws[q], .025)), float(np.quantile(draws[q], .975))]}
            for q in keys}


def fast_paired_diff(y, pa, pb, n_boot: int = 1000, seed: int = 0, k: int = 3,
                     keys=("macro_f1", "qwk", "mae")) -> dict:
    """A minus B on identical rows (for mae, negative diff = A better)."""
    y, pa, pb = map(np.asarray, (y, pa, pb))
    rng, n = np.random.default_rng(seed), len(y)
    d = {q: np.empty(n_boot) for q in keys}
    for b in range(n_boot):
        i = rng.integers(0, n, n)
        ma, mb = from_cm(confusion(y[i], pa[i], k)), from_cm(confusion(y[i], pb[i], k))
        for q in keys:
            d[q][b] = ma[q] - mb[q]
    A, B = fast_metrics(y, pa, k), fast_metrics(y, pb, k)
    out = {}
    for q in keys:
        p = 2 * min((d[q] <= 0).mean(), (d[q] >= 0).mean())
        out[q] = {"diff": float(A[q] - B[q]), "ci95": [float(np.quantile(d[q], .025)), float(np.quantile(d[q], .975))],
                  "p": float(min(1.0, max(p, 1 / n_boot)))}
    return out
