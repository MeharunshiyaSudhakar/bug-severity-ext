"""RQ1 breakdown for the IEEE Access paper: BugsRepo test reports with and without a filed severity.

  python scripts/rq1_filed_unfiled.py        -> results/paper_ieee/rq1_filed_unfiled.json

Input: results/labels_bugsrepo/test_predictions.npz (written by scripts/label_study.py). 'filed' == 3 means the reporter
set no severity; 'reporter' is the filed level, medium where none was filed. Paired bootstrap on the unfiled reports:
1,000 resamples, seed 0, two-sided p from the share of resampled differences on the other side of zero."""
from __future__ import annotations
import json
from pathlib import Path
import numpy as np
from sklearn.metrics import cohen_kappa_score, confusion_matrix, f1_score

ROOT = Path(__file__).resolve().parents[1]
z = np.load(ROOT / "results/labels_bugsrepo/test_predictions.npz")
y, filed = z["y"], z["filed"]
KEYS = ["reporter", "text_oUc", "text_nUr", "reporter_else_text", "text_plus_reporter"]


def m(yt, yp):
    return dict(n=int(len(yt)), macro_f1=round(float(f1_score(yt, yp, average="macro", labels=[0, 1, 2])), 4),
                qwk=round(float(cohen_kappa_score(yt, yp, weights="quadratic")), 4) if len(np.unique(np.r_[yt, yp])) > 1 else None,
                mae=round(float(np.abs(yt - yp).mean()), 4), acc=round(float((yt == yp).mean()), 4))


def main():
    has = filed < 3
    out = {}
    for name, mask in [("filed", has), ("unfiled", ~has)]:
        rows = {k: m(y[mask], z[k][mask]) for k in KEYS}
        rows["const_medium"] = m(y[mask], np.ones(mask.sum(), int))
        out[name] = {"n": int(mask.sum()), "final_mix": np.round(np.bincount(y[mask], minlength=3) / mask.sum(), 4).tolist(),
                     "metrics": rows}
    rng = np.random.default_rng(0)
    idx = np.where(~has)[0]

    def boot(a, b, n_boot=1000):
        ya, pa, pb = y[idx], a[idx], b[idx]
        f = lambda t, p: f1_score(t, p, average="macro", labels=[0, 1, 2])
        base = f(ya, pa) - f(ya, pb)
        ds = []
        for _ in range(n_boot):
            s = rng.integers(0, len(idx), len(idx))
            ds.append(f(ya[s], pa[s]) - f(ya[s], pb[s]))
        ds = np.array(ds)
        p = (1 + np.sum(ds <= 0)) / (n_boot + 1) if base > 0 else (1 + np.sum(ds >= 0)) / (n_boot + 1)
        return dict(diff=round(float(base), 4), ci95=np.round(np.percentile(ds, [2.5, 97.5]), 4).tolist(), p_two_sided=round(min(1, 2 * p), 4))

    out["unfiled_bootstrap"] = {"text_oUc vs const_medium": boot(z["text_oUc"], np.ones_like(y)),
                                "text_oUc vs text_nUr": boot(z["text_oUc"], z["text_nUr"])}
    out["unfiled_confusion_text_oUc"] = confusion_matrix(y[~has], z["text_oUc"][~has], labels=[0, 1, 2]).tolist()
    out["_source"] = ("labels_bugsrepo/test_predictions.npz (BugsRepo test split, 14,321 reports); filed==3 means no severity "
                      "filed; 'reporter' = filed level, medium if none; bootstrap 1000 resamples, seed 0")
    dst = ROOT / "results/paper_ieee/rq1_filed_unfiled.json"
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(json.dumps(out, indent=1) + "\n")
    print(json.dumps({k: out[k]["metrics"]["text_oUc"]["macro_f1"] for k in ("filed", "unfiled")}), json.dumps(out["unfiled_bootstrap"]))


if __name__ == "__main__":
    main()
