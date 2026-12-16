"""Train the triage assistant's model with the study's protocol and save it.

  python app/backend/train.py --data data/msr2013_timelines.csv.gz --name msr2013 --out app/backend/artifacts

--data: a timelines CSV (scripts/msr_timelines.py) with sev_first/sev_final, or any ordtriage CSV with a severity
column (then no change detector). Trains on the temporal training split, tunes on validation, reports test metrics,
and saves <name>.joblib plus <name>.json (metadata shown in the app)."""
from __future__ import annotations
import argparse, json, sys, time
from pathlib import Path
import joblib, numpy as np, pandas as pd
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(Path(__file__).resolve().parent))
from ordtriage import data as D, metrics as M
from ordtriage.data import SEVERITY_MAP
from triage_model import TriageModel


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True); ap.add_argument("--name", required=True)
    ap.add_argument("--out", default=str(Path(__file__).resolve().parent / "artifacts"))
    a = ap.parse_args()
    raw = pd.read_csv(a.data, dtype={"report_id": str, "title": str, "description": str}, low_memory=False)
    has_filed = "sev_first" in raw.columns
    src = raw.rename(columns={"sev_final": "severity"}) if has_filed else raw
    cols = [c for c in ["report_id", "id", "title", "description", "severity", "component", "product", "created_at", "creation_time"] if c in src.columns]
    df, rep = D.prepare(src[cols])
    tr, va, te = D.temporal_split(df, 0.1, 0.2)
    D.assert_no_leakage(tr, va, te, mode="temporal")
    filed = None
    if has_filed:
        fmap = raw.set_index("report_id")["sev_first"].map(SEVERITY_MAP)
        filed = lambda x: fmap.reindex(x["report_id"]).fillna(3).astype(int).to_numpy()   # 3 = reporter set none
    t0 = time.time()
    m = TriageModel().fit(tr, va, filed(tr) if filed else None, filed(va) if filed else None)
    S = np.c_[tuple(mm.decision_function(m.vec.transform(te["text"])) for mm in m.models)]
    from ordtriage import ordinal as O
    pte = O.decode_thresholds(S, m.thresholds)
    test = M.fast_metrics(te["severity"].to_numpy(), pte)
    meta = {"name": a.name, "data": Path(a.data).name, "trained_seconds": round(time.time() - t0, 1),
            "n_train_val_test": [len(tr), len(va), len(te)], "period": [str(df.time.min().date()), str(df.time.max().date())],
            "test_period_start": str(te.time.min().date()),
            "test": {k: round(float(test[k]), 4) for k in ("macro_f1", "qwk", "mae", "accuracy")}, **m.info()}
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    joblib.dump(m, out / f"{a.name}.joblib", compress=3)
    (out / f"{a.name}.json").write_text(json.dumps(meta, indent=1))
    print(json.dumps(meta, indent=1))


if __name__ == "__main__":
    main()
