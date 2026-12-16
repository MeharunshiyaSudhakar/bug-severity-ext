"""Fetch the change history (severity, priority, component, product, type) of the BugsRepo defects.

  python scripts/fetch_history.py --meta Bug_meta_data_230k_all.csv --out data/history

Writes two resumable CSV files in --out:
  changes.csv : bug_id, when, field, removed, added       (one row per field change; no user names or e-mails)
  done.csv    : bug_id, n_changes, status, fetched_at      (one row per bug requested; status ok | missing)
Bugs: BugsRepo metadata rows with type == defect and a severity that ordtriage maps (the paper's sample).
Polite pacing (default 0.6 s between batches of 50) and recursive bisection on errors, as in the description fetch.
Public data, read without login (https://wiki.mozilla.org/BMO/REST)."""
from __future__ import annotations
import argparse, csv, sys, time
from datetime import datetime, timezone
from pathlib import Path
import pandas as pd
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from ordtriage.data import SEVERITY_MAP
from ext.history import fetch_batch


def sample_ids(meta: str) -> list[int]:
    m = pd.read_csv(meta, usecols=["id", "severity", "type"], dtype=str, encoding_errors="replace").drop_duplicates("id")
    m = m[(m["type"].str.lower() == "defect") & (m["severity"].str.lower().str.strip().isin(SEVERITY_MAP))]
    return sorted({int(i) for i in m["id"] if str(i).isdigit()})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--meta", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--batch", type=int, default=50); ap.add_argument("--sleep", type=float, default=0.6)
    ap.add_argument("--limit", type=int, default=0); ap.add_argument("--max-minutes", type=float, default=0)
    a = ap.parse_args()
    ids = sample_ids(a.meta)
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    fc, fd = out / "changes.csv", out / "done.csv"
    done = set(pd.read_csv(fd, usecols=["bug_id"])["bug_id"].astype(int)) if fd.exists() else set()
    todo = [i for i in ids if i not in done]
    if a.limit:
        todo = todo[:a.limit]
    print(f"sample {len(ids):,} defects; done {len(done):,}; to fetch {len(todo):,}", flush=True)
    newc, newd = not fc.exists(), not fd.exists()
    t0, n_ok, n_rows = time.time(), 0, 0
    with fc.open("a", newline="", encoding="utf-8") as f1, fd.open("a", newline="", encoding="utf-8") as f2:
        wc, wd = csv.writer(f1), csv.writer(f2)
        if newc: wc.writerow(["bug_id", "when", "field", "removed", "added"])
        if newd: wd.writerow(["bug_id", "n_changes", "status", "fetched_at"])
        for s in range(0, len(todo), a.batch):
            chunk = todo[s:s + a.batch]
            got, failed = fetch_batch(chunk)
            now = datetime.now(timezone.utc).isoformat(timespec="seconds")
            for bid, rows in got.items():
                for r in rows:
                    wc.writerow([r["bug_id"], r["when"], r["field"], r["removed"], r["added"]])
                wd.writerow([bid, len(rows), "ok", now])
                n_ok += 1; n_rows += len(rows)
            for bid in failed:
                wd.writerow([bid, 0, "missing", now])
            f1.flush(); f2.flush()
            if (s // a.batch) % 50 == 0:
                el = time.time() - t0
                rate = (s + len(chunk)) / max(el, 1e-9)
                print(f"{s + len(chunk):,}/{len(todo):,} requested, {n_ok:,} ok, {n_rows:,} changes, {el:.0f}s, "
                      f"~{(len(todo) - s - len(chunk)) / max(rate, 1e-9) / 60:.0f} min left", flush=True)
            if a.max_minutes and time.time() - t0 > a.max_minutes * 60:
                print("time budget reached; rerun the same command to resume", flush=True)
                break
            time.sleep(a.sleep)
    print(f"done: {n_ok:,} bugs, {n_rows:,} change rows in {time.time() - t0:.0f}s")


if __name__ == "__main__":
    main()
