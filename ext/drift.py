"""Concept drift and retraining for severity prediction.

The test period is cut into calendar windows (quarters by default). Each strategy decides which past reports
train the model that predicts a window; every strategy predicts exactly the same test rows, so paired tests apply.

  static       train once on everything before the first test window; never update
  recal        static model, but re-tune the ordinal thresholds on the most recent labelled window
  expanding    retrain before every window on all reports filed before it
  sliding      retrain before every window on the last `window_days` of reports only

The model is the paper's calibrated ordinal LinearSVC (oUc): TF-IDF word 1-2 grams, two cumulative binary
LinearSVCs (y>0, y>1), thresholds tuned on a validation slice that is the latest 10% of each training set.
Validation and threshold tuning never see the window being predicted.
"""
from __future__ import annotations
import numpy as np
import pandas as pd
from sklearn.svm import LinearSVC
from ordtriage.linear import word_tfidf
from ordtriage import ordinal as O
from ordtriage.metrics import fast_metrics

K = 3


class OrdinalSVC:
    """oUc: vectoriser + 2 cumulative LinearSVCs + validation-tuned thresholds."""

    def __init__(self, C: float = 0.1, max_features: int = 150_000, seed: int = 0):
        self.C, self.max_features, self.seed = C, max_features, seed

    def fit(self, text_tr, y_tr, text_va, y_va):
        self.vec = word_tfidf(self.max_features)
        Xtr = self.vec.fit_transform(text_tr)
        y_tr = np.asarray(y_tr)
        self.models = [LinearSVC(C=self.C, random_state=self.seed).fit(Xtr, (y_tr > k).astype(int))
                       for k in range(K - 1)]
        self.thresholds = np.zeros(K - 1)
        self.tune(text_va, y_va)
        return self

    def scores(self, text) -> np.ndarray:
        X = self.vec.transform(text)
        return np.c_[tuple(m.decision_function(X) for m in self.models)]

    def tune(self, text, y):
        if len(text) and len(np.unique(y)) > 1:
            self.thresholds = O.tune_thresholds(self.scores(text), np.asarray(y))
        return self

    def predict(self, text) -> np.ndarray:
        return O.decode_thresholds(self.scores(text), self.thresholds)

    def oov_rate(self, text) -> float:
        """Share of test word tokens that the training vocabulary does not contain."""
        an = self.vec.build_analyzer()
        vocab = self.vec.vocabulary_
        tot = miss = 0
        for t in text:
            toks = [w for w in an(t) if " " not in w]       # unigrams only
            tot += len(toks)
            miss += sum(w not in vocab for w in toks)
        return miss / max(tot, 1)


def make_windows(time: pd.Series, start: pd.Timestamp, freq: str = "QS") -> list[tuple[pd.Timestamp, pd.Timestamp]]:
    """Consecutive calendar windows [a, b) from `start` to the last report (freq: 'QS' quarters, 'MS' months)."""
    start = pd.Timestamp(start)
    if time.dt.tz is not None and start.tz is None:
        start = start.tz_localize(time.dt.tz)
    end = time.max()
    edges = list(pd.date_range(start=start, end=end, freq=freq))
    if not edges or edges[0] > start:
        edges = [start] + edges
    edges.append(end + pd.Timedelta(seconds=1))
    return [(a, b) for a, b in zip(edges, edges[1:]) if b > a]


def _split_val(tr: pd.DataFrame, frac: float = 0.1) -> tuple[pd.DataFrame, pd.DataFrame]:
    tr = tr.sort_values(["time", "report_id"], kind="stable")
    n = int(len(tr) * (1 - frac))
    return tr.iloc[:n], tr.iloc[n:]


def js_divergence(p, q) -> float:
    p, q = np.asarray(p, float) + 1e-12, np.asarray(q, float) + 1e-12
    p, q = p / p.sum(), q / q.sum()
    m = (p + q) / 2
    return float(0.5 * (p * np.log2(p / m)).sum() + 0.5 * (q * np.log2(q / m)).sum())


def run(df: pd.DataFrame, start: pd.Timestamp, *, freq: str = "QS", window_days: int = 730,
        strategies=("static", "recal", "expanding", "sliding"), C: float = 0.1, min_test: int = 200,
        max_features: int = 150_000, log=print) -> tuple[pd.DataFrame, dict]:
    """df: output of ordtriage.data.prepare (deduplicated): report_id, text, severity, time.
    Returns (one row per window x strategy with metrics, {strategy: predictions aligned to test rows})."""
    df = df.sort_values(["time", "report_id"], kind="stable").reset_index(drop=True)
    start = pd.Timestamp(start)
    if df["time"].dt.tz is not None and start.tz is None:
        start = start.tz_localize(df["time"].dt.tz)
    wins = [w for w in make_windows(df["time"], start, freq)
            if ((df["time"] >= w[0]) & (df["time"] < w[1])).sum() >= min_test]
    rows, preds = [], {s: [] for s in strategies}
    test_idx = []
    base = df[df["time"] < start]
    tr0, va0 = _split_val(base)
    static = OrdinalSVC(C, max_features).fit(tr0["text"], tr0["severity"], va0["text"], va0["severity"])
    prior0 = np.bincount(base["severity"], minlength=K) / len(base)
    prev = None                                            # previous labelled window (for recal)
    for wi, (a, b) in enumerate(wins):
        te = df[(df["time"] >= a) & (df["time"] < b)]
        past = df[df["time"] < a]
        test_idx.append(te.index.values)
        y = te["severity"].values
        common = {"window": wi, "start": a.date().isoformat(), "end": (b - pd.Timedelta(seconds=1)).date().isoformat(),
                  "n_test": len(te), "share_low": float((y == 0).mean()), "share_high": float((y == 2).mean()),
                  "label_js_vs_base": js_divergence(np.bincount(y, minlength=K), prior0)}
        for s in strategies:
            if s == "static":
                m = static
            elif s == "recal":
                m = static
                saved = m.thresholds.copy()
                if prev is not None:
                    m.tune(prev["text"], prev["severity"])
            else:
                tr = past if s == "expanding" else past[past["time"] >= a - pd.Timedelta(days=window_days)]
                tr_, va_ = _split_val(tr)
                m = OrdinalSVC(C, max_features).fit(tr_["text"], tr_["severity"], va_["text"], va_["severity"])
            p = m.predict(te["text"])
            met = fast_metrics(y, p)
            rec_high = float(((p == 2) & (y == 2)).sum() / max((y == 2).sum(), 1))
            n_train = len(base) if s in ("static", "recal") else len(tr)
            rows.append({**common, "strategy": s, "n_train": n_train, "macro_f1": met["macro_f1"],
                         "qwk": met["qwk"], "mae": met["mae"], "recall_high": rec_high,
                         "oov": m.oov_rate(te["text"].values[:2000])})
            preds[s].append(p)
            if s == "recal":
                m.thresholds = saved
        prev = te
        log(f"window {wi} {common['start']}..{common['end']} n={len(te)} "
            + " ".join(f"{r['strategy']}={r['macro_f1']:.3f}" for r in rows[-len(strategies):]))
    out = {s: np.concatenate(v) for s, v in preds.items()}
    out["y_true"] = df.loc[np.concatenate(test_idx), "severity"].values
    out["report_id"] = df.loc[np.concatenate(test_idx), "report_id"].values
    out["window"] = np.concatenate([np.full(len(ix), i) for i, ix in enumerate(test_idx)])
    return pd.DataFrame(rows), out
