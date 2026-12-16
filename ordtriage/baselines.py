"""Module 1b: strong classical baselines (the bar any neural model must clear)."""
from __future__ import annotations
import json
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.svm import LinearSVC
from . import metrics as M


def build_pipeline(clf: str = "logreg", C: float = 4.0, seed: int = 0, max_features: int = 200_000):
    tfidf = TfidfVectorizer(ngram_range=(1, 2), min_df=2, max_features=max_features,
                            sublinear_tf=True, lowercase=True, strip_accents="unicode")
    if clf == "logreg":
        est = LogisticRegression(C=C, class_weight="balanced", max_iter=500, random_state=seed)
    elif clf == "linear_svc":
        est = LinearSVC(C=C / 8, class_weight="balanced", random_state=seed)
    else:
        raise ValueError(clf)
    return Pipeline([("tfidf", tfidf), ("clf", est)])


def majority_predict(y_train, n: int) -> np.ndarray:
    vals, counts = np.unique(y_train, return_counts=True)
    return np.full(n, vals[counts.argmax()])


def run_task(train: pd.DataFrame, evald: pd.DataFrame, target: str, clf: str, seed: int = 0,
             n_boot: int = 500) -> tuple[dict, pd.DataFrame]:
    """target: 'severity' (ordinal metrics) or 'component_g' (nominal metrics)."""
    if clf == "majority":
        pred = majority_predict(train[target].to_numpy(), len(evald))
    else:
        pipe = build_pipeline(clf, seed=seed).fit(train["text"], train[target])
        pred = pipe.predict(evald["text"])
    y = evald[target].to_numpy()
    if target == "severity":
        full = M.ordinal_metrics(y, pred)
        ci = {"macro_f1": M.summarize(lambda a, b: M.nominal_metrics(a, b)["macro_f1"], y, pred, n_boot),
              "qwk": M.summarize(lambda a, b: M.ordinal_metrics(a, b)["qwk"], y, pred, n_boot)}
    else:
        full = M.nominal_metrics(y, pred)
        ci = {"macro_f1": M.summarize(lambda a, b: M.nominal_metrics(a, b)["macro_f1"], y, pred, n_boot)}
    out = {"model": clf, "target": target, "seed": seed, "n_eval": int(len(y)),
           "metrics": full, "ci": ci}
    preds = pd.DataFrame({"report_id": evald["report_id"].to_numpy(), "y_true": y, "y_pred": pred})
    return out, preds


def run_all(train, evald, out_dir: str | Path, models=("majority", "logreg", "linear_svc"),
            targets=("severity", "component_g"), seed: int = 0, n_boot: int = 500) -> list[dict]:
    out_dir = Path(out_dir)
    results = []
    for t in targets:
        for m in models:
            res, preds = run_task(train, evald, t, m, seed, n_boot)
            d = out_dir / m / t
            d.mkdir(parents=True, exist_ok=True)
            (d / "metrics.json").write_text(json.dumps(res, indent=2))
            preds.to_csv(d / "predictions.csv", index=False)
            results.append(res)
    return results
