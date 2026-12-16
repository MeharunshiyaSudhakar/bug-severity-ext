"""Build the severity label timelines from the fetched history (RQ-E1).

  python scripts/build_labels.py --meta Bug_meta_data_230k_all.csv --history data/history --out results/labels

Writes timelines.csv (one row per defect) and label_summary.json (headline numbers)."""
from __future__ import annotations
import argparse, json, sys
from pathlib import Path
import pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ordtriage.data import SEVERITY_MAP
from ext.labels import timelines, summarize


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--meta", required=True); ap.add_argument("--history", required=True)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    m = pd.read_csv(a.meta, usecols=["id", "severity", "type", "creation_time"], dtype=str,
                    encoding_errors="replace").drop_duplicates("id")
    m = m[(m["type"].str.lower() == "defect") & (m["severity"].str.lower().str.strip().isin(SEVERITY_MAP))]
    m = m[m["id"].str.isdigit()]
    done = pd.read_csv(Path(a.history) / "done.csv")
    ok = set(done.loc[done["status"] == "ok", "bug_id"].astype(int))
    bugs = pd.DataFrame({"bug_id": m["id"].astype(int), "creation_time": m["creation_time"],
                         "severity": m["severity"].str.lower().str.strip()})
    n_all = len(bugs)
    bugs = bugs[bugs["bug_id"].isin(ok)]
    ch = pd.read_csv(Path(a.history) / "changes.csv", dtype={"removed": str, "added": str}, keep_default_na=False)
    t = timelines(bugs, ch)
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    t.to_csv(out / "timelines.csv", index=False)
    s = summarize(t)
    s["n_sample"] = int(n_all); s["n_with_history"] = int(len(bugs))
    (out / "label_summary.json").write_text(json.dumps(s, indent=1))
    print(json.dumps({k: v for k, v in s.items() if k != "transitions_first_to_final"}, indent=1))


if __name__ == "__main__":
    main()
