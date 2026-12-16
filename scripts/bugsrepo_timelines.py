"""Join the BugsRepo reports (title + description) with their severity timelines from the Bugzilla history, in the
format scripts/label_study.py reads.

  python scripts/bugsrepo_timelines.py --bmo data/bugsrepo_bmo.csv --timelines results/labels_bugsrepo/timelines.csv \
      --out data/bugsrepo_timelines.csv.gz

sev_first = the value at filing ('--' when the reporter set none), sev_final = the BugsRepo label (the paper's label).
Reports whose history could not be fetched are dropped and counted."""
from __future__ import annotations
import argparse
import pandas as pd


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bmo", required=True); ap.add_argument("--timelines", required=True); ap.add_argument("--out", required=True)
    a = ap.parse_args()
    b = pd.read_csv(a.bmo, dtype={"title": str, "description": str}, low_memory=False)
    t = pd.read_csv(a.timelines, dtype={"filing_raw": str})
    b["report_id"] = b["report_id"].astype(str)
    t["report_id"] = t["bug_id"].astype(str)
    d = b.merge(t[["report_id", "filing_raw", "hours_to_last_change"]], on="report_id", how="inner")
    print(f"reports {len(b):,}; with history {len(d):,}; dropped {len(b) - len(d):,}")
    opened = pd.to_datetime(d["created_at"], utc=True, errors="coerce")
    d["opened"] = (opened - pd.Timestamp("1970-01-01", tz="UTC")).dt.total_seconds()
    d["sev_final_when"] = d["opened"] + d["hours_to_last_change"].fillna(0) * 3600
    d["sev_first"] = d["filing_raw"].fillna("--").str.strip().str.lower()
    d["sev_final"] = d["severity"].astype(str).str.strip().str.lower()
    cols = ["report_id", "title", "description", "component", "product", "created_at", "opened",
            "sev_first", "sev_final", "sev_final_when"]
    d[cols].to_csv(a.out, index=False)
    print("filed values:", d["sev_first"].value_counts().head(8).to_dict())
    print(f"wrote {len(d):,} rows -> {a.out}")


if __name__ == "__main__":
    main()
