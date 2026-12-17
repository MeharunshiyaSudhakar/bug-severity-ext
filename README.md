# bug-severity-ext

Extension of the leak-free bug-severity prediction study (8th-semester project, Kongu Engineering College):
severity labels at filing time, concept drift and retraining, small LLMs under the same protocol, and a triage-assistant
demo. Plan and timeline: `PROJECT_PLAN.md`.

## Run the system

Three ways, from the easiest. Each one opens the system at http://localhost:8000 with the demo history loaded
(5,000 real MSR 2013 reports from after the model's training period, with their real final severities as the
triagers' decisions). Demo sign-ins, password `demo1234`: `admin@demo.local`, `triager@demo.local`,
`reporter@demo.local`.

**Windows, one click.** Install Python 3.12 or newer from https://www.python.org/downloads/ (tick "Add python.exe
to PATH"), then double-click `run_windows.bat`. The first run creates a private environment in `.venv`, installs the
packages and loads the demo data (a few minutes); later runs start in seconds and open the browser. Close the window to
stop.

**Linux or macOS.** `./start.sh` (Python 3.12 or newer); stop with Ctrl+C. `PORT=8080 ./start.sh` for another port.

**Docker.** `docker compose up --build`. Data (database, signing key, retrained models) is kept in the `triage-data`
volume. Copy `.env.example` to `.env` to create your own admin account, set the signing key, or start without the demo
data (`TRIAGE_DEMO=0`). `docker compose --profile postgres up --build` runs a second copy on PostgreSQL at port 8001.

**By hand.**

```bash
pip install -r app/requirements.txt
cd app/backend
python -m triage.cli create-admin --email you@college.edu --name "Your Name"   # asks for a password
python -m triage.cli demo-data && python -m triage.cli replay                   # optional demo users and history
uvicorn api:app --port 8000
```

The trained model (`app/backend/artifacts/*.joblib`) and the built web app (`app/frontend/dist`) are in the repository,
so Node is not needed to run the system. To change the front end: `cd app/frontend && npm install && npm run dev`
(port 5173, forwards `/api` to port 8000), then `npm run build`. Design: `docs/DESIGN.md`. Quality measurements:
`docs/QUALITY.md`. API documentation: http://localhost:8000/docs while the server runs.

## Documentation

| File | For |
|---|---|
| `docs/USER_MANUAL.md` | reporters, triagers and admins: every page, with screenshots |
| `docs/DESIGN.md` | requirements, use cases, architecture, database, API overview, lifecycles, deployment (with diagrams) |
| `docs/API.md` | every endpoint (generated from the code by `scripts/make_docs.py`; `--check` verifies it is current) |
| `docs/QUALITY.md` | measured performance and the security checks |
| `docs/diagrams/` | Mermaid sources with PNG and SVG renderings (`scripts/render_diagrams.sh`) |
| `docs/screens/` | screenshots (`scripts/take_screenshots.py` retakes them from a fresh demo) |
| `results/FINDINGS.md` | the research results, generated from `results/*/summary.json` |

## Reproduce the experiments

```bash
pip install -r requirements.txt
python -m pytest -q                                   # unit tests (synthetic data, no network)

# MSR 2013 (Eclipse + Mozilla): severity timelines from the public dataset's raw XML
python scripts/msr_timelines.py --raw <folder with eclipse/ and mozilla/> --out data/msr2013_timelines.csv.gz
python scripts/label_study.py --data data/msr2013_timelines.csv.gz --out results/labels_msr2013          # RQ-E1
python scripts/run_drift.py --data data/msr2013_timelines.csv.gz --start 2008-01-01 --window-days 730 --C 0.03 \
    --out results/drift_msr2013                                                                         # RQ-E2
python app/backend/train.py --data data/msr2013_timelines.csv.gz --name msr2013                         # demo model

# BugsRepo (Mozilla 2021-2024): needs access to bugzilla.mozilla.org (Kaggle notebook kaggle/bug_severity_08.ipynb)
python scripts/fetch_history.py --meta <Bug_meta_data_230k_all.csv> --out data/history
python scripts/build_labels.py  --meta <same file> --history data/history --out results/labels_bugsrepo
python scripts/run_drift.py --data data/bugsrepo_bmo.csv --start 2022-01-01 --window-days 365 --out results/drift_bugsrepo

# BugsRepo label study and production model (kaggle/bug_severity_09_small.ipynb), small LLMs (…_10_small, GPU) and
# LoRA fine-tuning (…_11_small, GPU): see scripts/label_study.py, scripts/llm_eval.py, scripts/lora_train.py
python scripts/make_findings.py                       # results/FINDINGS.md from the summary files
```

Every number in the report and paper comes from a `summary.json` under `results/`.
