"""Build kaggle/nb08_cell.py: ONE self-contained Kaggle code cell that unpacks this repository's code (embedded as
base64 tar.gz, so no upload or private-repo access is needed), runs the tests, downloads the BugsRepo metadata from
Zenodo, fetches the Bugzilla histories, builds the label timelines and, if notebook 06's output is attached
(data/bugsrepo_bmo.csv), runs the drift experiment. Results go to /kaggle/working/ext_results.zip.

  python scripts/make_kaggle_cell.py"""
import base64, io, tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILES = ["ordtriage/__init__.py", "ordtriage/data.py", "ordtriage/linear.py", "ordtriage/ordinal.py",
         "ordtriage/metrics.py", "ext/__init__.py", "ext/history.py", "ext/labels.py", "ext/drift.py",
         "scripts/fetch_history.py", "scripts/build_labels.py", "scripts/run_drift.py",
         "tests/test_ext.py", "pytest.ini"]

TEMPLATE = r'''# Bug Severity 08 - Bugzilla history, filing-time labels and drift (one cell; Internet ON, CPU is enough)
import base64, io, glob, os, subprocess, sys, tarfile, urllib.request, json
W = "/kaggle/working"; CODE = f"{W}/sev_ext"
os.makedirs(CODE, exist_ok=True)
_t = tarfile.open(fileobj=io.BytesIO(base64.b64decode(BUNDLE)), mode="r:gz")
try: _t.extractall(CODE, filter="data")
except TypeError: _t.extractall(CODE)          # older Python without extraction filters (bundle is our own code)
def sh(cmd):
    print("$", cmd, flush=True)
    r = subprocess.run(cmd, shell=True, cwd=CODE)
    if r.returncode: raise SystemExit(f"failed: {cmd}")
sh("python -m pytest -q")
# BugsRepo metadata (Zenodo record 15004067)
meta = f"{W}/Bug_meta_data_230k_all.csv"
if not os.path.exists(meta):
    rec = json.loads(urllib.request.urlopen("https://zenodo.org/api/records/15004067", timeout=60).read())
    files = rec["files"] if isinstance(rec["files"], list) else list(rec["files"].get("entries", {}).values())
    names = [(x.get("key") or x.get("filename")) for x in files]; print("Zenodo files:", names)
    f = [x for x, n in zip(files, names) if n == "Bug_meta_data_230k_all.csv" or n.lower().startswith("bug_meta")][0]
    print("downloading", f.get("key"), round(f.get("size", 0) / 1e6, 1), "MB", flush=True)
    urllib.request.urlretrieve(f["links"].get("self") or f["links"].get("content"), meta)
sh(f"python scripts/fetch_history.py --meta {meta} --out {W}/history --max-minutes 600")
sh(f"python scripts/build_labels.py --meta {meta} --history {W}/history --out {W}/ext_results/labels")
bmo = sorted(glob.glob("/kaggle/input/**/bugsrepo_bmo.csv", recursive=True))
print("notebook 06 data:", bmo)
if bmo:
    sh(f"python scripts/run_drift.py --data {bmo[0]} --start 2022-01-01 --window-days 365 --out {W}/ext_results/drift_bugsrepo")
sh(f"cd {W} && zip -qr ext_results.zip ext_results history/done.csv")
print("DONE - download /kaggle/working/ext_results.zip and history/changes.csv")
'''


def main():
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as t:
        for f in FILES:
            t.add(ROOT / f, arcname=f)
    b64 = base64.b64encode(buf.getvalue()).decode()
    out = ROOT / "kaggle" / "nb08_cell.py"
    out.parent.mkdir(exist_ok=True)
    out.write_text(f'BUNDLE = "{b64}"\n' + TEMPLATE)
    print(out, out.stat().st_size, "bytes")


if __name__ == "__main__":
    main()
