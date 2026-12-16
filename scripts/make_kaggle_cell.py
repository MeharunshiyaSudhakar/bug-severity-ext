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
         "tests/test_ext.py", "pytest.ini", "scripts/bugsrepo_timelines.py", "scripts/label_study.py",
         "app/backend/train.py", "app/backend/triage_model.py", "ext/llm.py", "scripts/llm_eval.py",
         "scripts/lora_train.py"]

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
found = sorted(glob.glob("/kaggle/input/**/Bug_meta_data_230k_all.csv", recursive=True))
meta = found[0] if found else f"{W}/Bug_meta_data_230k_all.csv"
print("BugsRepo metadata:", meta, flush=True)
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


TEMPLATE09 = r'''# Bug Severity 09 - filed vs final severity and the demo model on BugsRepo (one cell; CPU)
# Inputs: output of notebook 08 (history/changes.csv, history/done.csv), output of notebook 06 (data/bugsrepo_bmo.csv),
# and the bugsrepo dataset (Bug_meta_data_230k_all.csv).
import base64, io, glob, os, subprocess, tarfile
W = "/kaggle/working"; CODE = f"{W}/sev_ext"
os.makedirs(CODE, exist_ok=True)
_t = tarfile.open(fileobj=io.BytesIO(base64.b64decode(BUNDLE)), mode="r:gz")
try: _t.extractall(CODE, filter="data")
except TypeError: _t.extractall(CODE)
def sh(cmd):
    print("$", cmd, flush=True)
    r = subprocess.run(cmd, shell=True, cwd=CODE)
    if r.returncode: raise SystemExit(f"failed: {cmd}")
def find(name):
    f = sorted(glob.glob(f"/kaggle/input/**/{name}", recursive=True))
    if not f: raise SystemExit(f"input file {name} not found - attach the notebook outputs listed above")
    print(name, "->", f[0], flush=True); return f[0]
meta, changes, bmo = find("Bug_meta_data_230k_all.csv"), find("changes.csv"), find("bugsrepo_bmo.csv")
hist = os.path.dirname(changes)
sh("python -m pytest -q tests/test_ext.py")
sh(f"python scripts/build_labels.py --meta {meta} --history {hist} --out {W}/ext_results/labels_bugsrepo")
sh(f"python scripts/bugsrepo_timelines.py --bmo {bmo} --timelines {W}/ext_results/labels_bugsrepo/timelines.csv --out {W}/bugsrepo_timelines.csv.gz")
sh(f"python scripts/label_study.py --data {W}/bugsrepo_timelines.csv.gz --out {W}/ext_results/label_study_bugsrepo")
sh(f"python app/backend/train.py --data {W}/bugsrepo_timelines.csv.gz --name bugsrepo --out {W}/ext_results/artifacts")
sh(f"cd {W} && rm -f ext_results_09.zip && zip -qr ext_results_09.zip ext_results -x '*timelines.csv'")
print("DONE")
'''


HEAD_GPU = r'''import base64, io, glob, os, subprocess, tarfile
W = "/kaggle/working"; CODE = f"{W}/sev_ext"
os.makedirs(CODE, exist_ok=True)
_t = tarfile.open(fileobj=io.BytesIO(base64.b64decode(BUNDLE)), mode="r:gz")
try: _t.extractall(CODE, filter="data")
except TypeError: _t.extractall(CODE)
def sh(cmd):
    print("$", cmd, flush=True)
    r = subprocess.run(cmd, shell=True, cwd=CODE)
    if r.returncode: raise SystemExit(f"failed: {cmd}")
def find(name):
    f = sorted(glob.glob(f"/kaggle/input/**/{name}", recursive=True))
    if not f: raise SystemExit(f"input file {name} not found - attach the output of notebook 06")
    print(name, "->", f[0], flush=True); return f[0]
bmo = find("bugsrepo_bmo.csv")
sh("nvidia-smi --query-gpu=name,memory.total --format=csv")
'''

TEMPLATE10 = ("# Bug Severity 10 - small LLMs, zero-shot and few-shot, vs the calibrated ordinal SVM (one cell; GPU T4, Internet ON)\n"
              + HEAD_GPU + r'''
sh(f"python scripts/llm_eval.py --data {bmo} --models Qwen/Qwen2.5-1.5B-Instruct Qwen/Qwen2.5-3B-Instruct "
   f"--n-test 2000 --n-val 1000 --k 4 --batch 8 --out {W}/ext_results/llm_bugsrepo")
sh(f"cd {W} && rm -f ext_results_10.zip && zip -qr ext_results_10.zip ext_results")
print("DONE")
''')

TEMPLATE11 = ("# Bug Severity 11 - LoRA fine-tuned small LLM vs the calibrated ordinal SVM (one cell; GPU T4, Internet ON)\n"
              + HEAD_GPU + r'''
sh("pip install -q peft")
sh(f"python scripts/lora_train.py --data {bmo} --model Qwen/Qwen2.5-0.5B --max-train 30000 --epochs 2 "
   f"--max-len 256 --batch 16 --grad-accum 2 --max-minutes 360 --out {W}/ext_results/lora_bugsrepo")
sh(f"cd {W} && rm -f ext_results_11.zip && zip -qr ext_results_11.zip ext_results -x '*adapter*'")
print("DONE")
''')


def write_nb(path, title, body):
    import json
    nb = {"nbformat": 4, "nbformat_minor": 5,
          "metadata": {"kernelspec": {"name": "python3", "display_name": "Python 3", "language": "python"},
                       "language_info": {"name": "python"}},
          "cells": [{"cell_type": "markdown", "id": "intro", "metadata": {}, "source": [title]},
                    {"cell_type": "code", "id": "run", "metadata": {}, "execution_count": None, "outputs": [],
                     "source": body.splitlines(keepends=True)}]}
    path.write_text(json.dumps(nb, indent=1))


def main():
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as t:
        for f in FILES:
            t.add(ROOT / f, arcname=f)
    b64 = base64.b64encode(buf.getvalue()).decode()
    out = ROOT / "kaggle" / "nb08_cell.py"
    out.parent.mkdir(exist_ok=True)
    lines = [b64[i:i + 76] for i in range(0, len(b64), 76)]          # short lines: editors choke on one 25 kB line
    bundle = "BUNDLE = (\n" + "".join(f'    "{l}"\n' for l in lines) + ")\n"
    out.write_text(bundle + TEMPLATE)
    (ROOT / "kaggle" / "nb09_cell.py").write_text(bundle + TEMPLATE09)
    print(out, out.stat().st_size, "bytes")
    import json
    src = out.read_text()
    nb = {"nbformat": 4, "nbformat_minor": 5,
          "metadata": {"kernelspec": {"name": "python3", "display_name": "Python 3", "language": "python"},
                       "language_info": {"name": "python"}},
          "cells": [{"cell_type": "markdown", "id": "intro", "metadata": {}, "source": [
                         "# Bug Severity 08 - Bugzilla history, filing-time labels and drift\n",
                         "Settings: Internet ON, CPU. Inputs: BugsRepo metadata (bugsrepo dataset) and the output of notebook 06 "
                         "(data/bugsrepo_bmo.csv). The code is embedded in the next cell; its source is in the private repository "
                         "bug-severity-ext (scripts/make_kaggle_cell.py builds this notebook)."]},
                    {"cell_type": "code", "id": "run", "metadata": {}, "execution_count": None, "outputs": [],
                     "source": src.splitlines(keepends=True)}]}
    nbp = ROOT / "kaggle" / "bug_severity_08.ipynb"
    nbp.write_text(json.dumps(nb, indent=1))
    nb["cells"][0]["source"] = ["# Bug Severity 09 - filed vs final severity and the demo model on BugsRepo\n",
                                "CPU. Inputs: outputs of notebooks 08 and 06, and the bugsrepo dataset."]
    nb["cells"][1]["source"] = (ROOT / "kaggle" / "nb09_cell.py").read_text().splitlines(keepends=True)
    (ROOT / "kaggle" / "bug_severity_09.ipynb").write_text(json.dumps(nb, indent=1))
    write_nb(ROOT / "kaggle" / "bug_severity_10.ipynb",
             "# Bug Severity 10 - small LLMs (zero-shot, few-shot) vs oUc\nGPU T4, Internet ON. Input: output of notebook 06.",
             bundle + TEMPLATE10)
    write_nb(ROOT / "kaggle" / "bug_severity_11.ipynb",
             "# Bug Severity 11 - LoRA fine-tuned small LLM vs oUc\nGPU T4, Internet ON. Input: output of notebook 06.",
             bundle + TEMPLATE11)
    print(nbp, "and notebooks 09, 10, 11")


if __name__ == "__main__":
    main()
