# bug-severity-ext

Extension of the leak-free bug-severity prediction study: severity labels at filing time, concept drift and
retraining, small LLMs under the same protocol, and a triage-assistant demo. See `PROJECT_PLAN.md`.

```bash
pip install -r requirements.txt
python -m pytest -q                       # unit tests (synthetic data, no network)

# RQ-E1: label timelines (needs access to bugzilla.mozilla.org)
python scripts/fetch_history.py --meta <BugsRepo Bug_meta_data_230k_all.csv> --out data/history
python scripts/build_labels.py  --meta <same file> --history data/history --out results/labels

# RQ-E2: drift and retraining
python scripts/run_drift.py --data data/bugsrepo_bmo.csv --start 2022-01-01 --window-days 365 --out results/drift_bugsrepo
```
