"""RQ-E1: the reporter's filed severity versus the final (triaged) severity, under the paper's leak-free protocol.

  python scripts/label_study.py --data data/msr2013_timelines.csv.gz --out results/labels_msr2013

Input: one row per report with report_id, title, description, component, product, created_at, sev_first (value at
filing; '--' or any non-severity value = the reporter set none), sev_final (final value), opened and sev_final_when
(epoch seconds). The sample and the temporal 70/10/20 split are exactly the paper's (the final value is the label;
deduplication before the split). Compared on the same test rows:
  reporter            the filed level (medium where the reporter set none)
  reporter_else_text  the filed level, or the text model's prediction where the reporter set none
  text_oUc, text_nUr  the paper's TF-IDF linear models (C tuned on validation), trained on final labels
  text+reporter       ordinal LinearSVC on TF-IDF plus a one-hot of the filed level (with an 'unset' category)
  text_oUc_filing     oUc trained on the filed labels (rows with a filed severity) instead of the final labels
Metrics on all test rows and on the rows with a filed severity. Change detector (rows with a filed severity only): does
the filed level differ from the final one? (LinearSVC on TF-IDF + filed level + component, C and class weight chosen by
validation average precision, F1 threshold chosen on validation). Writes summary.json."""
from __future__ import annotations
import argparse, json, sys
from pathlib import Path
import numpy as np, pandas as pd, scipy.sparse as sp
from sklearn.metrics import average_precision_score, f1_score, precision_score, recall_score
from sklearn.preprocessing import OneHotEncoder
from sklearn.svm import LinearSVC
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ordtriage import data as D, linear as L, metrics as M, ordinal as O
from ordtriage.data import SEVERITY_MAP

NAMES = ["low", "medium", "high"]


def ord_fit(Xa, ya, Xv, yv, Xt, Cs=(0.03, 0.1, 0.3)):
    best = None
    for C in Cs:
        S = []
        for k in range(2):
            m = LinearSVC(C=C, random_state=0).fit(Xa, (ya > k).astype(int))
            S.append((m.decision_function(Xv), m.decision_function(Xt)))
        Sv, St = np.c_[S[0][0], S[1][0]], np.c_[S[0][1], S[1][1]]
        t = O.tune_thresholds(Sv, yv)
        s = M.fast_metrics(yv, O.decode_thresholds(Sv, t))["macro_f1"]
        if best is None or s > best[0]:
            best = (s, C, O.decode_thresholds(St, t))
    return best


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--n-boot", type=int, default=1000)
    a = ap.parse_args()
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    raw = pd.read_csv(a.data, dtype={"report_id": str, "title": str, "description": str}, low_memory=False)
    df, rep = D.prepare(raw.rename(columns={"sev_final": "severity"})[
        ["report_id", "title", "description", "severity", "component", "product", "created_at"]])
    first = raw.set_index("report_id")[["sev_first", "sev_final_when", "opened"]]
    tr, va, te = D.temporal_split(df, 0.1, 0.2)
    leak = D.assert_no_leakage(tr, va, te, mode="temporal")
    add = lambda x: x.join(first, on="report_id").assign(first_level=lambda z: z["sev_first"].map(SEVERITY_MAP))
    df2, tr, va, te = (add(x) for x in (df, tr, va, te))

    # ---- descriptive: filed vs final level on the whole sample
    ok = df2["first_level"].notna()
    ct = pd.crosstab(df2.loc[ok, "first_level"].map(lambda v: NAMES[int(v)]),
                     df2.loc[ok, "severity"].map(lambda v: NAMES[v])).reindex(index=NAMES, columns=NAMES, fill_value=0)
    ch = ok & (df2["first_level"] != df2["severity"])
    days = (df2.loc[ch, "sev_final_when"] - df2.loc[ch, "opened"]) / 86400
    agree = lambda x: float((x.loc[x.first_level.notna(), "first_level"] == x.loc[x.first_level.notna(), "severity"]).mean())
    desc = {"n_sample": int(len(df2)), "filing_not_severity": int((~ok).sum()), "level_agreement": agree(df2),
            "transitions_rows_filed_cols_final": ct.to_dict(orient="index"), "level_changed": int(ch.sum()),
            "changed_up": int((df2.loc[ch, "severity"] > df2.loc[ch, "first_level"]).sum()),
            "changed_down": int((df2.loc[ch, "severity"] < df2.loc[ch, "first_level"]).sum()),
            "days_to_final_value_changed_median": float(days.median()),
            "changed_within_1_day": float((days <= 1).mean()), "changed_within_30_days": float((days <= 30).mean()),
            "agreement_by_split": {n: agree(x) for n, x in (("train", tr), ("val", va), ("test", te))}}

    # ---- predictors on the temporal test set
    vec = L.word_tfidf()
    Xtr, Xva, Xte = vec.fit_transform(tr["text"]), vec.transform(va["text"]), vec.transform(te["text"])
    ytr, yva, yte = (x["severity"].to_numpy() for x in (tr, va, te))
    f_of = lambda x: x["first_level"].fillna(3).astype(int).to_numpy()    # 3 = the reporter set no severity
    ftr, fva, fte = f_of(tr), f_of(va), f_of(te)
    oh = lambda f: sp.csr_matrix(np.eye(4, dtype=np.float32)[f])
    has = fte < 3
    tuned, info = L.fit_predict_tuned(Xtr, ytr, Xva, yva, Xte)
    preds = {"reporter": np.where(has, fte, 1), "text_oUc": tuned["ordinal-unbal-cal"], "text_nUr": tuned["nominal-unbal-raw"]}
    preds["reporter_else_text"] = np.where(has, fte, preds["text_oUc"])
    _, C1, preds["text+reporter"] = ord_fit(sp.hstack([Xtr, oh(ftr)]).tocsr(), ytr, sp.hstack([Xva, oh(fva)]).tocsr(), yva,
                                            sp.hstack([Xte, oh(fte)]).tocsr())
    ktr = ftr < 3
    _, C2, preds["text_oUc_filing"] = ord_fit(Xtr[ktr], ftr[ktr], Xva, yva, Xte)
    def metrics(y, p):
        m = M.fast_metrics(y, p)
        return {**{k: m[k] for k in ("macro_f1", "qwk", "mae", "accuracy")},
                "recall_low_med_high": [float(((p == k) & (y == k)).sum() / max((y == k).sum(), 1)) for k in range(3)]}
    res = {n: metrics(yte, p) for n, p in preds.items()}
    res_filed = {n: metrics(yte[has], p[has]) for n, p in preds.items()} if has.any() else {}
    coverage = {"test_with_filed_severity": float(has.mean()), "train_with_filed_severity": float(ktr.mean())}
    paired = {f"{x} vs {y}": M.fast_paired_diff(yte, preds[x], preds[y], a.n_boot) for x, y in
              [("reporter", "text_oUc"), ("reporter_else_text", "text_oUc"), ("text+reporter", "reporter"),
               ("text_oUc", "text_oUc_filing")]}

    # ---- change detection
    # change detection on the rows where the reporter filed a severity
    chg = lambda x: (x["first_level"] != x["severity"]).to_numpy().astype(int)
    tr, va, te = tr[ftr < 3], va[fva < 3], te[has]
    Xtr, Xva, Xte = Xtr[ftr < 3], Xva[fva < 3], Xte[has]
    ftr, fva, fte_all, fte = ftr[ftr < 3], fva[fva < 3], fte, fte[has]
    yte_f = yte[has]
    ctr, cva, cte = chg(tr), chg(va), chg(te)
    rules = {n: {"flagged": float((preds[n][has] != fte).mean()),
                 "precision": float(precision_score(cte, (preds[n][has] != fte).astype(int), zero_division=0)),
                 "recall": float(recall_score(cte, (preds[n][has] != fte).astype(int))),
                 "predicts_final_on_changed": float(np.mean(preds[n][has][cte == 1] == yte_f[cte == 1]))}
             for n in ("text_oUc", "text_nUr", "text+reporter")}
    vocab = D.fit_component_vocab(tr)
    cg = lambda x: D.apply_component_vocab(x, vocab)["component_g"].to_numpy()
    enc = OneHotEncoder(handle_unknown="ignore").fit(pd.DataFrame({"c": cg(tr), "f": ftr}))
    Z = lambda X, x, f: sp.hstack([X, enc.transform(pd.DataFrame({"c": cg(x), "f": f}))]).tocsr()
    Ztr, Zva, Zte = Z(Xtr, tr, ftr), Z(Xva, va, fva), Z(Xte, te, fte)
    best = None
    for C in (0.01, 0.03, 0.1, 0.3):
        for cw in (None, "balanced"):
            m = LinearSVC(C=C, class_weight=cw, random_state=0).fit(Ztr, ctr)
            apv = average_precision_score(cva, m.decision_function(Zva))
            if best is None or apv > best[0]:
                best = (apv, C, cw, m)
    ap_va, Cc, cw, mc = best
    sv, st = mc.decision_function(Zva), mc.decision_function(Zte)
    qs = np.quantile(sv, np.linspace(0.5, 0.999, 300))
    thr = qs[int(np.argmax([f1_score(cva, (sv >= q).astype(int)) for q in qs]))]
    fl = (st >= thr).astype(int)
    rng = np.random.default_rng(0); apb = []
    for _ in range(a.n_boot):
        i = rng.integers(0, len(cte), len(cte)); apb.append(average_precision_score(cte[i], st[i]))
    det = {"C": Cc, "class_weight": cw, "test_prevalence": float(cte.mean()), "val_AP": float(ap_va),
           "test_AP": float(average_precision_score(cte, st)), "test_AP_ci95": [float(q) for q in np.quantile(apb, [.025, .975])],
           "at_val_f1_threshold": {"flagged": float(fl.mean()), "precision": float(precision_score(cte, fl)),
                                   "recall": float(recall_score(cte, fl)), "f1": float(f1_score(cte, fl))},
           "review_top": {f"{int(k * 100)}%": {"precision": float(cte[st >= np.quantile(st, 1 - k)].mean()),
                                               "recall": float(cte[st >= np.quantile(st, 1 - k)].sum() / cte.sum())}
                          for k in (0.01, 0.05, 0.10)}}
    summary = {"data": a.data, "data_report": rep, "leakage": leak, "n": [int(len(ytr)), int(len(yva)), int(len(yte))],
               "coverage": coverage, "test_metrics_filed_rows": res_filed,
               "chosen_C": {"text+reporter": C1, "text_oUc_filing": C2, **{k: v["C"] for k, v in info.items()}},
               "filing_vs_final": desc, "test_metrics": res, "paired_bootstrap": paired,
               "change_flag_rules": rules, "change_detector": det}
    (out / "summary.json").write_text(json.dumps(summary, indent=1, default=float))
    np.savez_compressed(out / "test_predictions.npz", y=yte, filed=fte_all, change_rows=has, changed=cte, change_score=st,
                        **{k.replace("+", "_plus_"): v for k, v in preds.items()})
    for n, r in res.items():
        print(f"{n:18s} macroF1={r['macro_f1']:.4f} QWK={r['qwk']:.4f} MAE={r['mae']:.4f}")
    print("coverage", coverage, " level agreement", round(desc["level_agreement"], 4), " change detector test AP", round(det["test_AP"], 3))


if __name__ == "__main__":
    main()
