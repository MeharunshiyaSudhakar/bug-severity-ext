# Severity prediction under real triage conditions (8th-semester extension)

Extension of the leak-free bug-severity study (EMSE submission). Same protocol, same library (`ordtriage/`, copied
unchanged), new questions. Deadline: **9 January 2027** (project report, journal paper draft, working demo).

## Research questions

| RQ | Question | Data | Status |
|---|---|---|---|
| E1 | How often is the severity a reporter files still the final label, and do models trained on final labels still work on filing-time labels? | BugsRepo (Mozilla) + Bugzilla change history | code + tests done; history fetch on Kaggle |
| E2 | How much does a fixed model lose over time, and which update schedule (threshold recalibration, expanding or sliding retraining) recovers it? | BugsRepo (2021-2024, quarterly) and MSR 2013 | code + tests done |
| E3 | Do small open LLMs (zero-shot, few-shot, LoRA) beat the calibrated ordinal SVM under the same leak-free split? | BugsRepo temporal split | planned (week 2-3) |
| Demo | A triage assistant: paste a report, get a severity with calibrated confidence, similar past reports and a drift monitor | FastAPI + React | planned (week 1-3) |

Jira and GitHub trackers are future scope (stated in the report's conclusion).

## Timeline

| Week | Research | Demo | Writing |
|---|---|---|---|
| 16-22 Dec | Fetch histories; build filing-time labels; drift experiments | Back end with the oUc model | Report outline |
| 23-29 Dec | Label-noise experiments (train/test on filing vs final labels); LLM zero/few-shot | React front end | Methods chapter |
| 30 Dec-5 Jan | LoRA fine-tune; statistics; figures | Drift screen | Results chapters; paper draft |
| 6-8 Jan | Final checks | Demo rehearsal | Report final; slides |

## Rules carried over from the EMSE study

1. Deduplicate before any split; split by time; the leakage assertions must pass.
2. Tune only on validation data that precedes the test period.
3. Every compared method predicts the same test rows; paired bootstrap per pair, Wilcoxon over windows or folds,
   Holm correction across pairs.
4. Every number in the report and paper comes from a results file written by a script in this repository.

## Layout

```
ordtriage/            library from the EMSE study (unchanged)
ext/history.py        Bugzilla history client (no user names or e-mails stored)
ext/labels.py         filing-time / first-set / final severity timelines
ext/drift.py          windowed evaluation of static, recal, expanding and sliding strategies
scripts/fetch_history.py, build_labels.py, run_drift.py
kaggle/               self-contained notebook cells for runs that need Bugzilla access
tests/                unit tests on synthetic data (python -m pytest)
```
