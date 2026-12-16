# Severity prediction under real triage conditions (8th-semester extension)

Extension of the leak-free bug-severity study (EMSE submission). Same protocol, same library (`ordtriage/`).
Final review: **9 January 2027**. Deliverables: project report, journal paper draft, working demo.

## Research questions

| RQ | Question | Data | Status |
|---|---|---|---|
| E1 | How often do triagers keep the reporter's filed severity, and what can a model add? | MSR 2013; BugsRepo + Bugzilla history | MSR done; BugsRepo on Kaggle (nb08, nb09) |
| E2 | How much does a fixed model lose over time; which update schedule recovers it? | MSR 2013; BugsRepo | MSR done; BugsRepo on Kaggle (nb08) |
| E3 | Do small open LLMs (zero-shot, few-shot, LoRA) beat the calibrated ordinal SVM under the same split? | BugsRepo test sample | 23-27 Dec (Kaggle GPU) |
| Demo | Triage assistant: severity, confidence, explanation, similar reports, "second look" flag, drift monitor | FastAPI + React | v1 done; BugsRepo model and packaging 21-31 Dec |

Jira and GitHub trackers: future work (conclusion of the report and paper).

## Steps

| # | Step | Who | By |
|---|---|---|---|
| 1 | Repository, code, tests; MSR 2013 label and drift studies; demo v1 | Claude | done 16 Dec |
| 2 | Kaggle nb08: Bugzilla histories of 71,879 BugsRepo defects; BugsRepo drift | Claude | 16 Dec |
| 3 | Kaggle nb09: BugsRepo filed-vs-final study; demo model on BugsRepo | Claude | 17 Dec |
| 4 | Send the 8th-semester report template (or 7TH_SEM.docx); confirm the main story | You | 18 Dec |
| 5 | Figures and tables for E1 and E2; results chapter notes | Claude | 20 Dec |
| 6 | Kaggle nb10 (GPU): zero-shot and few-shot LLMs on a fixed BugsRepo test sample, paired with oUc | Claude | 24 Dec |
| 7 | Kaggle nb11 (GPU): LoRA fine-tune of a small LLM, same sample and statistics | Claude | 27 Dec |
| 8 | Demo v2: BugsRepo model as default, dataset switch, LLM comparison page, Windows run script | Claude | 29 Dec |
| 9 | Run the demo on your laptop and report anything that breaks | You | 30 Dec |
| 10 | Project report draft in the college format (60-page limit, SDG mapping, author-year references) | Claude | 2 Jan |
| 11 | Journal paper draft (venue chosen by you; no overlap with the EMSE paper) | Claude | 4 Jan |
| 12 | Review with the guide; front matter (certificates, acknowledgements, signatures) | You | 5 Jan |
| 13 | Final-review slides; demo recording as a backup | Claude | 6 Jan |
| 14 | Number check against results files; format check; final PDFs | Claude | 7 Jan |
| 15 | College plagiarism check; rehearse demo and talk | You | 8 Jan |
| 16 | Final review and submission | You | 9 Jan |

## Rules carried over from the EMSE study

1. Deduplicate before any split; split by time; the leakage assertions must pass.
2. Tune only on validation data that precedes the test period.
3. Every compared method predicts the same test rows; paired bootstrap per pair, Wilcoxon over windows or folds,
   Holm correction across pairs.
4. Every number in the report and paper comes from a results file written by a script in this repository
   (`results/FINDINGS.md` is generated from them).
