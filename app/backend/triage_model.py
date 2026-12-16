"""The triage assistant's model: the paper's calibrated ordinal LinearSVC (oUc) plus three things a triager needs
around a prediction - how reliable a prediction of this confidence has been, which words pushed it, and which past
reports are most similar. When the reporter's own severity is given, a change detector says whether triagers are
likely to change it (RQ-E1).

All tuning uses the validation slice that precedes the test period (same protocol as the study)."""
from __future__ import annotations
import numpy as np
import pandas as pd
import scipy.sparse as sp
from sklearn.preprocessing import OneHotEncoder
from sklearn.metrics import average_precision_score, f1_score
from sklearn.svm import LinearSVC
from ordtriage import data as D, metrics as M, ordinal as O
from ordtriage.linear import word_tfidf

NAMES = ["low", "medium", "high"]


class TriageModel:
    def __init__(self, Cs=(0.03, 0.1, 0.3), n_similar_pool: int = 30000, seed: int = 0):
        self.Cs, self.n_pool, self.seed = Cs, n_similar_pool, seed

    # ------------------------------------------------------------------ training
    def fit(self, tr: pd.DataFrame, va: pd.DataFrame, filed_tr=None, filed_va=None):
        """tr/va: prepared frames (text, severity, component, report_id, time); filed_*: reporter level 0/1/2 or None."""
        self.vec = word_tfidf()
        Xtr, Xva = self.vec.fit_transform(tr["text"]), self.vec.transform(va["text"])
        ytr, yva = tr["severity"].to_numpy(), va["severity"].to_numpy()
        best = None
        for C in self.Cs:
            ms = [LinearSVC(C=C, random_state=self.seed).fit(Xtr, (ytr > k).astype(int)) for k in range(2)]
            Sv = np.c_[tuple(m.decision_function(Xva) for m in ms)]
            t = O.tune_thresholds(Sv, yva)
            f = M.fast_metrics(yva, O.decode_thresholds(Sv, t))["macro_f1"]
            if best is None or f > best[0]:
                best = (f, C, ms, t, Sv)
        self.val_macro_f1, self.C, self.models, self.thresholds, Sv = best
        # reliability by confidence: margin = distance of the scores to the nearest threshold
        pv = O.decode_thresholds(Sv, self.thresholds)
        mv = self._margin(Sv)
        self.margin_edges = np.quantile(mv, [1 / 3, 2 / 3]).tolist()
        bins = np.digitize(mv, self.margin_edges)
        self.reliability = [float((pv[bins == b] == yva[bins == b]).mean()) for b in range(3)]
        self.terms = np.array(self.vec.get_feature_names_out())
        # similar past reports: the most recent training reports
        pool = tr.sort_values("time").tail(self.n_pool)
        # plain object columns, so the saved model loads without pyarrow (pandas 3 may back strings with it)
        self.pool = pool[["report_id", "text", "severity", "component"]].reset_index(drop=True).astype(
            {"report_id": object, "text": object, "component": object})
        self.pool.columns = pd.Index(list(self.pool.columns), dtype=object)
        self.pool_X = self.vec.transform(self.pool["text"])
        # change detector (only when reporter severities are known)
        self.change = None
        if filed_tr is not None:
            # only reports whose reporter filed a severity (3 = none filed) can have it changed
            ktr, kva = np.asarray(filed_tr) < 3, np.asarray(filed_va) < 3
            tr, va, Xtr, Xva = tr[ktr], va[kva], Xtr[ktr], Xva[kva]
            ytr, yva = ytr[ktr], yva[kva]
            filed_tr, filed_va = np.asarray(filed_tr)[ktr], np.asarray(filed_va)[kva]
            self.vocab = D.fit_component_vocab(tr)
            cg = lambda x: D.apply_component_vocab(x, self.vocab)["component_g"].to_numpy()
            self.enc = OneHotEncoder(handle_unknown="ignore").fit(pd.DataFrame({"c": cg(tr), "f": filed_tr}))
            Z = lambda X, x, f: sp.hstack([X, self.enc.transform(pd.DataFrame({"c": cg(x), "f": f}))]).tocsr()
            ctr = (filed_tr != ytr).astype(int); cva = (filed_va != yva).astype(int)
            Ztr, Zva = Z(Xtr, tr, filed_tr), Z(Xva, va, filed_va)
            bc = None
            for C in (0.01, 0.03, 0.1):
                m = LinearSVC(C=C, random_state=self.seed).fit(Ztr, ctr)
                a = average_precision_score(cva, m.decision_function(Zva))
                if bc is None or a > bc[0]:
                    bc = (a, m)
            sv = bc[1].decision_function(Zva)
            qs = np.quantile(sv, np.linspace(0.5, 0.999, 300))
            thr = float(qs[int(np.argmax([f1_score(cva, (sv >= q).astype(int)) for q in qs]))])
            flagged = sv >= thr
            self.change = {"model": bc[1], "threshold": thr, "val_ap": float(bc[0]), "trained_on": int(len(ctr)),
                           "val_precision": float(cva[flagged].mean()) if flagged.any() else 0.0,
                           "val_base_rate": float(cva.mean())}
        return self

    def _margin(self, S):
        return np.min(np.abs(S - self.thresholds[None, :]), axis=1)

    # ------------------------------------------------------------------ inference
    def predict(self, title: str, description: str = "", component: str | None = None,
                reporter_severity: str | None = None, k_similar: int = 5, k_terms: int = 6) -> dict:
        return self.predict_many([(title, description, component, reporter_severity)], k_similar, k_terms)[0]

    def predict_levels(self, texts) -> np.ndarray:
        """Only the predicted level (0/1/2) for many texts: for evaluation and monitoring."""
        X = self.vec.transform(list(texts))
        return O.decode_thresholds(np.c_[tuple(m.decision_function(X) for m in self.models)], self.thresholds)

    def oov_rate(self, texts) -> float:
        """Share of word tokens the model's vocabulary does not know (a simple sign of vocabulary change)."""
        an = self.vec.build_analyzer()
        vocab = self.vec.vocabulary_
        known = total = 0
        for t in texts:
            toks = [w for w in an(t) if " " not in w]          # unigrams only
            total += len(toks); known += sum(w in vocab for w in toks)
        return 0.0 if total == 0 else 1 - known / total

    def predict_many(self, items, k_similar: int = 5, k_terms: int = 6) -> list[dict]:
        """items: (title, description, component, reporter_severity) tuples. Vectorised over the batch."""
        items = list(items)
        if not items:
            return []
        texts = [(str(t) + " . " + str(d or "")).strip() for t, d, _, _ in items]
        X = self.vec.transform(texts).tocsr()
        S = np.c_[tuple(m.decision_function(X) for m in self.models)]
        lvls = O.decode_thresholds(S, self.thresholds)
        margins = self._margin(S)
        bins = np.digitize(margins, self.margin_edges)
        sims = (X @ self.pool_X.T).tocsr()                     # cosine: both sides are L2-normalised TF-IDF
        coefs = [m.coef_[0] for m in self.models]
        # change detector for the rows whose reporter gave a severity
        rs = [(r or "").strip().lower() for _, _, _, r in items]
        filed = [D.SEVERITY_MAP.get(r) for r in rs]
        change_scores = {}
        rows = [i for i, f in enumerate(filed) if f is not None]
        if self.change is not None and rows:
            comp = pd.DataFrame({"component": [items[i][2] or "" for i in rows]})
            cg = D.apply_component_vocab(comp, self.vocab)["component_g"].to_numpy()
            Z = sp.hstack([X[rows], self.enc.transform(pd.DataFrame({"c": cg, "f": [filed[i] for i in rows]}))]).tocsr()
            for i, v in zip(rows, self.change["model"].decision_function(Z)):
                change_scores[i] = float(v)
        out = []
        for i in range(len(items)):
            lvl = int(lvls[i]); b = int(bins[i])
            k = 0 if lvl == 0 else 1 if lvl == 2 else int(np.argmin(np.abs(S[i] - self.thresholds)))
            row = X.getrow(i); idx = row.indices
            contrib = row.data * coefs[k][idx]
            order = np.argsort(contrib)
            up = [{"term": self.terms[idx[j]], "weight": round(float(contrib[j]), 4)} for j in order[::-1][:k_terms] if contrib[j] > 0]
            down = [{"term": self.terms[idx[j]], "weight": round(float(contrib[j]), 4)} for j in order[:k_terms] if contrib[j] < 0]
            srow = sims.getrow(i)
            top = srow.indices[np.argsort(srow.data)[::-1][:k_similar]] if srow.nnz else []
            sv = dict(zip(srow.indices, srow.data))
            similar = [{"report_id": str(self.pool.at[j, "report_id"]), "text": str(self.pool.at[j, "text"])[:200],
                        "severity": NAMES[int(self.pool.at[j, "severity"])], "similarity": round(float(sv[j]), 3)}
                       for j in top if sv[j] > 0]
            r = {"severity": NAMES[lvl], "level": lvl, "scores": [round(float(v), 4) for v in S[i]],
                 "boundary": ["low | medium", "medium | high"][k],
                 "confidence": ["low", "medium", "high"][b], "validation_accuracy_at_this_confidence": round(self.reliability[b], 3),
                 "toward_higher": up, "toward_lower": down, "similar": similar, "review": None}
            if filed[i] is not None:
                rev = {"reporter_level": NAMES[filed[i]], "model_agrees": filed[i] == lvl}
                if i in change_scores:
                    rev.update(change_score=round(change_scores[i], 4), flag=bool(change_scores[i] >= self.change["threshold"]))
                r["review"] = rev
            out.append(r)
        return out

    def info(self) -> dict:
        return {"model": "TF-IDF word 1-2 grams + ordinal LinearSVC (2 cumulative tasks), thresholds tuned on validation",
                "C": self.C, "val_macro_f1": round(self.val_macro_f1, 4), "thresholds": [round(float(t), 4) for t in self.thresholds],
                "reliability_by_confidence": dict(zip(["low", "medium", "high"], [round(r, 3) for r in self.reliability])),
                "vocabulary": int(len(self.terms)), "similar_pool": int(len(self.pool)),
                "change_detector": None if self.change is None else {k: v for k, v in self.change.items() if k != "model"}}
