"""Severity timelines for the MSR 2013 Eclipse & Mozilla dataset (Lamkanfi et al. 2013).

  python scripts/msr_timelines.py --raw data/raw_msr2013 --out data/msr2013_timelines.csv.gz

--raw is the folder holding eclipse/ and mozilla/ (from the two tar.gz files at
github.com/ansymo/msr2013-bug_dataset/tree/master/data). One row per report: title as first recorded, final component,
opening time, and the severity value at filing (first update, recorded at the opening time) and the final value."""
from __future__ import annotations
import argparse, os
import xml.etree.ElementTree as ET
import pandas as pd


def updates(path):
    out = {}
    for _, el in ET.iterparse(path, events=("end",)):
        if el.tag == "report":
            ups = []
            for u in el.findall("update"):
                w, v = u.findtext("when"), u.findtext("what")
                if v is not None and w and w.strip().lstrip("-").isdigit():
                    ups.append((int(w), v.strip().lower()))
            ups.sort(key=lambda x: x[0])
            out[el.get("id")] = ups
            el.clear()
    return out


def opening(path):
    out = {}
    for _, el in ET.iterparse(path, events=("end",)):
        if el.tag == "report":
            t = el.findtext("opening_time")
            if t and t.strip().isdigit():
                out[el.get("id")] = int(t)
            el.clear()
    return out


def build(raw: str) -> pd.DataFrame:
    rows = []
    for eco in ("eclipse", "mozilla"):
        for prod in sorted(os.listdir(os.path.join(raw, eco))):
            d = os.path.join(raw, eco, prod)
            sev, comp, title = updates(f"{d}/severity.xml"), updates(f"{d}/component.xml"), updates(f"{d}/short_desc.xml")
            for rid, ts in opening(f"{d}/reports.xml").items():
                s, c, ti = sev.get(rid), comp.get(rid), title.get(rid)
                if not s or not c or not ti:
                    continue
                rows.append({"report_id": f"{prod}-{rid}", "title": ti[0][1], "description": "", "product": prod,
                             "ecosystem": eco, "component": c[-1][1], "opened": ts,
                             "sev_first": s[0][1], "sev_first_when": s[0][0], "sev_final": s[-1][1],
                             "sev_final_when": s[-1][0], "n_sev_updates": len(s), "sev_path": "|".join(v for _, v in s)})
    df = pd.DataFrame(rows)
    df["created_at"] = pd.to_datetime(df["opened"], unit="s", utc=True)
    return df


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", required=True); ap.add_argument("--out", required=True)
    a = ap.parse_args()
    df = build(a.raw)
    df.to_csv(a.out, index=False)
    print(f"{len(df):,} reports -> {a.out}")


if __name__ == "__main__":
    main()
