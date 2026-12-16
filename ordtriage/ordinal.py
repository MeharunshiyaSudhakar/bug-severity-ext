"""Module 2a: framework-free (numpy) ordinal + imbalance maths. Fully unit-tested on CPU.
The torch model in model.py mirrors corn_targets/corn_decode exactly."""
from __future__ import annotations
import numpy as np
from sklearn.metrics import f1_score


def corn_targets(y, num_classes: int):
    """CORN (Shi et al. 2023) conditional binary tasks.
    Task k (0..K-2) is trained only on samples with y>=k; its target is 1[y>k].
    Returns (targets [n,K-1], mask [n,K-1])."""
    y = np.asarray(y)
    ks = np.arange(num_classes - 1)
    mask = (y[:, None] >= ks[None, :]).astype(np.float32)
    target = (y[:, None] > ks[None, :]).astype(np.float32)
    return target, mask


def corn_cumprobs(logits) -> np.ndarray:
    """P(y>k) = prod_{j<=k} sigmoid(logit_j). Shape [n, K-1], monotone non-increasing."""
    p = 1.0 / (1.0 + np.exp(-np.asarray(logits, float)))
    return np.cumprod(p, axis=1)


def corn_class_probs(logits) -> np.ndarray:
    c = corn_cumprobs(logits)
    n = c.shape[0]
    first = 1.0 - c[:, :1]
    mid = c[:, :-1] - c[:, 1:]
    last = c[:, -1:]
    return np.concatenate([first, mid, last], axis=1).reshape(n, -1)


def corn_decode(logits) -> np.ndarray:
    return (corn_cumprobs(logits) > 0.5).sum(axis=1)


def class_balanced_weights(counts, beta: float = 0.999) -> np.ndarray:
    """Effective-number weights (Cui et al. 2019), normalised to sum to K."""
    counts = np.asarray(counts, float)
    w = (1.0 - beta) / (1.0 - np.power(beta, np.maximum(counts, 1)))
    return w * len(counts) / w.sum()


def log_prior(counts) -> np.ndarray:
    counts = np.asarray(counts, float)
    return np.log(counts / counts.sum())


def tune_class_bias(probs, y_true, grid=np.linspace(-2, 2, 41), rounds: int = 3) -> np.ndarray:
    """Coordinate ascent on per-class additive log-biases to maximise macro-F1.
    MUST be fitted on VALIDATION predictions only, then applied unchanged to test."""
    logp = np.log(np.clip(np.asarray(probs, float), 1e-9, 1))
    y_true = np.asarray(y_true)
    b = np.zeros(logp.shape[1])
    best = f1_score(y_true, (logp + b).argmax(1), average="macro", zero_division=0)
    for _ in range(rounds):
        for k in range(len(b)):
            for g in grid:
                cand = b.copy(); cand[k] = g
                s = f1_score(y_true, (logp + cand).argmax(1), average="macro", zero_division=0)
                if s > best + 1e-12:
                    best, b = s, cand
    return b


def apply_class_bias(probs, bias) -> np.ndarray:
    return (np.log(np.clip(np.asarray(probs, float), 1e-9, 1)) + np.asarray(bias)).argmax(1)


# ---------------------------------------------------------------- score-space calibration (linear models)
def _mf1(y, pred, k):
    from .metrics import confusion, from_cm
    return from_cm(confusion(y, pred, k))["macro_f1"]


def tune_score_bias(scores, y, grid=np.linspace(-1.5, 1.5, 61), rounds: int = 3) -> np.ndarray:
    """Additive per-class bias on raw decision scores, argmax decoding. Fit on VALIDATION only."""
    S, y = np.asarray(scores, float), np.asarray(y)
    k = S.shape[1]
    b = np.zeros(k)
    best = _mf1(y, (S + b).argmax(1), k)
    for _ in range(rounds):
        for c in range(k):
            for g in grid:
                cand = b.copy(); cand[c] = g
                s = _mf1(y, (S + cand).argmax(1), k)
                if s > best + 1e-12:
                    best, b = s, cand
    return b


def decode_thresholds(S, t) -> np.ndarray:
    """Cumulative (Frank & Hall style) decoding: class = number of thresholds exceeded."""
    return (np.asarray(S) > np.asarray(t)[None, :]).sum(1)


def tune_thresholds(S, y, init=None, rounds: int = 3, n_cand: int = 80) -> np.ndarray:
    """Coordinate ascent on per-column thresholds maximising macro-F1. VALIDATION data only."""
    S, y = np.asarray(S, float), np.asarray(y)
    m = S.shape[1]
    k = m + 1
    t = np.zeros(m) if init is None else np.asarray(init, float).copy()
    best = _mf1(y, decode_thresholds(S, t), k)
    for _ in range(rounds):
        for j in range(m):
            for g in np.unique(np.quantile(S[:, j], np.linspace(0.01, 0.99, n_cand))):
                cand = t.copy(); cand[j] = g
                s = _mf1(y, decode_thresholds(S, cand), k)
                if s > best + 1e-12:
                    best, t = s, cand
    return t
