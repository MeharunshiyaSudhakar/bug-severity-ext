"""Module 3: CPU-feasible ordinal / imbalance-aware linear models on TF-IDF features.
2x2x2 ablation grid:  kind {nominal, ordinal(Frank&Hall)}  x  class-balance {off,on}  x  val-calibration {off,on}
plus an ordinal-regression baseline (Ridge + tuned cut-points) and the majority baseline."""
from __future__ import annotations
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import Ridge
from sklearn.svm import LinearSVC
from . import ordinal as O

K = 3


def word_tfidf(max_features: int = 150_000) -> TfidfVectorizer:
    return TfidfVectorizer(ngram_range=(1, 2), min_df=3, max_features=max_features, sublinear_tf=True,
                           strip_accents="unicode", dtype=np.float32)


def _balanced_sample_weight(y):
    c = np.bincount(y, minlength=K).astype(float)
    return (len(y) / (K * np.maximum(c, 1)))[y]


def fit_predict_all(Xtr, ytr, Xva, yva, Xte, C: float = 0.5, seed: int = 0) -> tuple[dict, dict]:
    """Returns (test predictions per method, fitted-calibration info per method)."""
    ytr, yva = np.asarray(ytr), np.asarray(yva)
    preds, info = {}, {}
    preds["majority"] = np.full(Xte.shape[0], np.bincount(ytr).argmax())
    for bal in (False, True):
        tag = "bal" if bal else "unbal"
        cw = "balanced" if bal else None
        # nominal one-vs-rest
        m = LinearSVC(C=C, class_weight=cw, random_state=seed).fit(Xtr, ytr)
        Sva, Ste = m.decision_function(Xva), m.decision_function(Xte)
        preds[f"nominal-{tag}-raw"] = Ste.argmax(1)
        b = O.tune_score_bias(Sva, yva)
        preds[f"nominal-{tag}-cal"] = (Ste + b).argmax(1)
        info[f"nominal-{tag}-cal"] = {"bias": b.tolist()}
        # ordinal, cumulative binary tasks y>k
        Sva_o, Ste_o = [], []
        for k in range(K - 1):
            mk = LinearSVC(C=C, class_weight=cw, random_state=seed).fit(Xtr, (ytr > k).astype(int))
            Sva_o.append(mk.decision_function(Xva)); Ste_o.append(mk.decision_function(Xte))
        Sva_o, Ste_o = np.c_[tuple(Sva_o)], np.c_[tuple(Ste_o)]
        preds[f"ordinal-{tag}-raw"] = O.decode_thresholds(Ste_o, np.zeros(K - 1))
        t = O.tune_thresholds(Sva_o, yva)
        preds[f"ordinal-{tag}-cal"] = O.decode_thresholds(Ste_o, t)
        info[f"ordinal-{tag}-cal"] = {"thresholds": t.tolist()}
    # classic ordinal-regression baseline
    r = Ridge(alpha=1.0, solver="sparse_cg", max_iter=200, tol=1e-3, random_state=seed)
    r.fit(Xtr, ytr.astype(float), sample_weight=_balanced_sample_weight(ytr))
    rva, rte = r.predict(Xva), r.predict(Xte)
    t = O.tune_thresholds(np.c_[rva, rva], yva, init=[0.5, 1.5])
    preds["ridge-bal-cal"] = O.decode_thresholds(np.c_[rte, rte], t)
    info["ridge-bal-cal"] = {"thresholds": t.tolist()}
    return preds, info


def fit_predict_tuned(Xtr, ytr, Xva, yva, Xte, Cs=(0.03, 0.1, 0.3), seed: int = 0):
    """Same protocol for EVERY method: pick C by validation macro-F1, report test predictions at that C.
    (Calibrated methods tune thresholds on the same validation set, so their validation score is slightly
    optimistic; the test set is never touched.)"""
    import scipy.sparse as sp
    from .metrics import fast_metrics
    nv = Xva.shape[0]
    Xev = sp.vstack([Xva, Xte]).tocsr()
    best = {}
    for C in Cs:
        preds, info = fit_predict_all(Xtr, ytr, Xva, yva, Xev, C=C, seed=seed)
        for n, p in preds.items():
            s = fast_metrics(yva, p[:nv])["macro_f1"]
            if n not in best or s > best[n][0]:
                best[n] = (s, C, p[nv:], info.get(n, {}))
    return ({n: b[2] for n, b in best.items()},
            {n: {"C": b[1], "val_macro_f1": b[0], **b[3]} for n, b in best.items()})


def fit_predict_mlp(Xtr, ytr, Xva, yva, Xte, epochs: int = 8, hidden: int = 64, seed: int = 0):
    """Feed-forward neural baseline on TF-IDF (NOT a recurrent/transformer model). Epoch chosen by validation
    macro-F1 (raw argmax); then the same validation-fitted class-bias calibration as the linear models."""
    import warnings
    from sklearn.neural_network import MLPClassifier
    from .metrics import fast_metrics
    warnings.filterwarnings("ignore")
    m = MLPClassifier(hidden_layer_sizes=(hidden,), batch_size=512, alpha=1e-4, random_state=seed)
    best = (-1, None, None, 0)
    for ep in range(epochs):
        m.partial_fit(Xtr, ytr, classes=np.arange(K))
        pv = m.predict_proba(Xva)
        s = fast_metrics(yva, pv.argmax(1))["macro_f1"]
        if s > best[0]:
            best = (s, pv, m.predict_proba(Xte), ep + 1)
    _, pv, pt, ep = best
    b = O.tune_class_bias(pv, yva)
    return {"mlp-raw": pt.argmax(1), "mlp-cal": O.apply_class_bias(pt, b)}, {"epochs": ep, "bias": b.tolist()}
