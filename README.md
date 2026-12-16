# bug-severity-ext

Extension of the leak-free bug-severity prediction study (8th-semester project, Kongu Engineering College):
severity labels at filing time, concept drift and retraining, small LLMs under the same protocol, and a triage-assistant
demo. Plan and timeline: `PROJECT_PLAN.md`.

## Run the system

```bash
pip install -r app/requirements.txt
cd app/backend
python -m triage.cli create-admin --email you@college.edu --name "Your Name"   # asks for a password
uvicorn api:app --port 8000                                                     # open http://localhost:8000
```

Sign in as the admin, add users (reporter, triager, admin) and a project on the Admin page, then submit or import
reports. For a quick try-out, `python -m triage.cli demo-data` creates three demo users (password `demo1234`) and a
Firefox project — for local demos only.

The trained model (`app/backend/artifacts/*.joblib`) and the built web app (`app/frontend/dist`) are in the repository,
so Node is not needed to run the system. To change the front end: `cd app/frontend && npm install && npm run dev`
(port 5173, forwards `/api` to port 8000), then `npm run build`. Design: `docs/DESIGN.md`. API documentation:
http://localhost:8000/docs while the server runs.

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
```

Every number in the report and paper comes from a `summary.json` under `results/`.
