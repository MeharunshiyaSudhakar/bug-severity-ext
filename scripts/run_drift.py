"""Drift and retraining experiment (RQ-E2).

  python scripts/run_drift.py --data data/bugsrepo_bmo.csv --start 2022-01-01 --window-days 365 --out results/drift_bugsrepo
  python scripts/run_drift.py --data data/msr2013_timelines.csv.gz --start 2008-01-01 --window-days 730 --C 0.03 --out results/drift_msr2013

Writes windows.csv (one row per window x strategy), predictions.npz, and summary.json with paired tests:
per strategy pair, a paired bootstrap on the pooled test rows and a Wilcoxon signed-rank test over windows,
Holm-corrected across the pairs. All numbers in the report come from these files."""
from __future__ import annotations
import argparse, json, sys, time
from pathlib import Path
import numpy as np, pandas as pd
from scipy.stats import wilcoxon
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ordtriage import data as D, metrics as M
from ext import drift as R

PAIRS = [("expanding", "static"), ("sliding", "static"), ("recal", "static"), ("sliding", "expanding")]


def holm(ps: list[float]) -> list[float]:
    o = np.argsort(ps); m = len(ps); adj = np.empty(m); run = 0.0
    for r, i in enumerate(o):
        run = max(run, min(1.0, (m - r) * ps[i])); adj[i] = run
    return adj.tolist()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--start", required=True, help="first day of the first test window, e.g. 2021-01-01")
    ap.add_argument("--freq", default="QS"); ap.add_argument("--window-days", type=int, default=730)
    ap.add_argument("--C", type=float, default=0.1); ap.add_argument("--n-boot", type=int, default=1000)
    ap.add_argument("--max-features", type=int, default=150_000)
    a = ap.parse_args()
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    raw = D.load_table(a.data)
    if "sev_final" in raw.columns:                     # a timelines file (scripts/msr_timelines.py): final label
        raw = raw.rename(columns={"sev_final": "severity"})[
            ["report_id", "title", "description", "severity", "component", "product", "created_at"]]
    df, rep = D.prepare(raw)
    t0 = time.time()
    win, pr = R.run(df, pd.Timestamp(a.start), freq=a.freq, window_days=a.window_days, C=a.C,
                    max_features=a.max_features)
    win.to_csv(out / "windows.csv", index=False)
    np.savez_compressed(out / "predictions.npz", **pr)
    y = pr["y_true"]
    summ = {"data_report": rep, "args": vars(a), "seconds": round(time.time() - t0, 1),
            "n_windows": int(win["window"].nunique()), "n_test": int(len(y)), "pooled": {}, "paired": {}}
    for s in ("static", "recal", "expanding", "sliding"):
        summ["pooled"][s] = M.fast_metrics(y, pr[s])
    pw, pb = [], []
    for A, B in PAIRS:
        boot = M.fast_paired_diff(y, pr[A], pr[B], a.n_boot)
        wa = win[win.strategy == A].sort_values("window")["macro_f1"].values
        wb = win[win.strategy == B].sort_values("window")["macro_f1"].values
        w = wilcoxon(wa, wb) if np.any(wa != wb) else None
        summ["paired"][f"{A} vs {B}"] = {"bootstrap": boot, "windows_better": int((wa > wb).sum()),
                                         "windows_worse": int((wa < wb).sum()),
                                         "wilcoxon_p": float(w.pvalue) if w else 1.0}
        pw.append(summ["paired"][f"{A} vs {B}"]["wilcoxon_p"]); pb.append(boot["macro_f1"]["p"])
    for (A, B), h1, h2 in zip(PAIRS, holm(pw), holm(pb)):
        summ["paired"][f"{A} vs {B}"]["wilcoxon_p_holm"] = h1
        summ["paired"][f"{A} vs {B}"]["bootstrap_p_holm"] = h2
    (out / "summary.json").write_text(json.dumps(summ, indent=1, default=str))
    print(json.dumps({k: v["macro_f1"] for k, v in summ["pooled"].items()}, indent=1))


if __name__ == "__main__":
    main()
