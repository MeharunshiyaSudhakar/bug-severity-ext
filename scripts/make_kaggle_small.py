"""Build kaggle/sev_ext_code.zip (the code, uploaded once as the private Kaggle dataset 'sev-ext-code') and small
notebooks kaggle/bug_severity_{09,10,11}_small.ipynb whose single cell unzips that code and runs the step.
Small cells keep Kaggle's editor responsive (the embedded-bundle notebooks froze it).

  python scripts/make_kaggle_small.py"""
import json, re, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILES = eval(re.search(r"FILES = (\[.*?\])", (ROOT / "scripts" / "make_kaggle_cell.py").read_text(), re.S).group(1))
HEAD = '''import glob, os, subprocess, zipfile
W = "/kaggle/working"; CODE = f"{W}/sev_ext"
z = sorted(glob.glob("/kaggle/input/**/sev_ext_code.zip", recursive=True))
if z:
    zipfile.ZipFile(z[0]).extractall(CODE)
else:                                   # Kaggle unpacks an uploaded zip: find the unpacked code (ext/llm.py is ours only)
    import shutil
    d = sorted(glob.glob("/kaggle/input/**/ext/llm.py", recursive=True))
    if not d: raise SystemExit("attach the sev-ext-code dataset")
    shutil.copytree(os.path.dirname(os.path.dirname(d[0])), CODE, dirs_exist_ok=True)
print("code from", z[0] if z else os.path.dirname(os.path.dirname(d[0])), flush=True)
def sh(cmd):
    print("$", cmd, flush=True)
    r = subprocess.run(cmd, shell=True, cwd=CODE)
    if r.returncode: raise SystemExit(f"failed: {cmd}")
def find(name):
    f = sorted(glob.glob(f"/kaggle/input/**/{name}", recursive=True))
    if not f: raise SystemExit(f"input file {name} not found")
    print(name, "->", f[0], flush=True); return f[0]
'''
BODY = {
    "09": '''meta, changes, bmo = find("Bug_meta_data_230k_all.csv"), find("changes.csv"), find("bugsrepo_bmo.csv")
hist = os.path.dirname(changes)
sh("python -m pytest -q tests/test_ext.py")
sh(f"python scripts/build_labels.py --meta {meta} --history {hist} --out {W}/ext_results/labels_bugsrepo")
sh(f"python scripts/bugsrepo_timelines.py --bmo {bmo} --timelines {W}/ext_results/labels_bugsrepo/timelines.csv --out {W}/bugsrepo_timelines.csv.gz")
sh(f"python scripts/label_study.py --data {W}/bugsrepo_timelines.csv.gz --out {W}/ext_results/label_study_bugsrepo")
sh(f"python app/backend/train.py --data {W}/bugsrepo_timelines.csv.gz --name bugsrepo --out {W}/ext_results/artifacts")
sh(f"cd {W} && rm -f ext_results_09.zip && zip -qr ext_results_09.zip ext_results -x '*timelines.csv'")
print("DONE")
''',
    "10": '''bmo = find("bugsrepo_bmo.csv")
sh("nvidia-smi --query-gpu=name,memory.total --format=csv")
sh(f"python scripts/llm_eval.py --data {bmo} --models Qwen/Qwen2.5-1.5B-Instruct Qwen/Qwen2.5-3B-Instruct "
   f"--n-test 2000 --n-val 1000 --k 4 --batch 8 --out {W}/ext_results/llm_bugsrepo")
sh(f"cd {W} && rm -f ext_results_10.zip && zip -qr ext_results_10.zip ext_results")
print("DONE")
''',
    "11": '''bmo = find("bugsrepo_bmo.csv")
sh("nvidia-smi --query-gpu=name,memory.total --format=csv")
sh("pip install -q peft && pip uninstall -y -q torchao")   # new peft refuses the old torchao on Kaggle; we do not use torchao
sh(f"python scripts/lora_train.py --data {bmo} --model Qwen/Qwen2.5-0.5B --max-train 30000 --epochs 2 "
   f"--max-len 256 --batch 16 --grad-accum 2 --max-minutes 360 --out {W}/ext_results/lora_bugsrepo")
sh(f"cd {W} && rm -f ext_results_11.zip && zip -qr ext_results_11.zip ext_results -x '*adapter*'")
print("DONE")
'''}
TITLES = {"09": "# Bug Severity 09 - reporter vs final severity, and the system model, on BugsRepo\nCPU. Inputs: sev-ext-code dataset, outputs of notebooks 08 and 06, bugsrepo dataset.",
          "10": "# Bug Severity 10 - small LLMs (zero-shot, few-shot) vs oUc\nGPU T4, Internet ON. Inputs: sev-ext-code dataset, output of notebook 06.",
          "11": "# Bug Severity 11 - LoRA fine-tuned small LLM vs oUc\nGPU T4, Internet ON. Inputs: sev-ext-code dataset, output of notebook 06."}


def main():
    with zipfile.ZipFile(ROOT / "kaggle" / "sev_ext_code.zip", "w", zipfile.ZIP_DEFLATED) as z:
        for f in FILES:
            z.write(ROOT / f, f)
    for n, body in BODY.items():
        code = HEAD + body
        compile(code, n, "exec")
        nb = {"nbformat": 4, "nbformat_minor": 5,
              "metadata": {"kernelspec": {"name": "python3", "display_name": "Python 3", "language": "python"},
                           "language_info": {"name": "python"}},
              "cells": [{"cell_type": "markdown", "id": "intro", "metadata": {}, "source": [TITLES[n]]},
                        {"cell_type": "code", "id": "run", "metadata": {}, "execution_count": None, "outputs": [],
                         "source": code.splitlines(keepends=True)}]}
        (ROOT / "kaggle" / f"bug_severity_{n}_small.ipynb").write_text(json.dumps(nb, indent=1))
    print("built sev_ext_code.zip and small notebooks 09, 10, 11")


if __name__ == "__main__":
    main()
