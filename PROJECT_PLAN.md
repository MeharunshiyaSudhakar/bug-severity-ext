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

### Part A: Project (report, demo and final review on 9 Jan)

1. Repository, code and tests - done
2. MSR 2013: filed vs final severity study - done
3. MSR 2013: drift and retraining study - done
4. BugsRepo: fetch the Bugzilla history of every defect (Kaggle nb08) - running
5. BugsRepo: drift and retraining study (Kaggle nb08) - running
6. BugsRepo: filed vs final severity study and demo model (Kaggle nb09)
7. LLMs zero-shot and few-shot on a fixed BugsRepo test sample (Kaggle nb10, GPU)
8. LLM fine-tuned with LoRA on the same sample (Kaggle nb11, GPU)
9. Figures and tables for all results
10. Demo v1 - done
11. Demo v2: BugsRepo model, dataset switch, LLM comparison page, Windows start file
12. You: run the demo on your laptop and report problems
13. You: send the 8th-semester report template (or 7TH_SEM.docx)
14. Project report in the college format
15. You: guide review; certificates, acknowledgements, signatures
16. Final-review slides and a backup recording of the demo
17. Number check against results files; format check; final PDF
18. You: college plagiarism check; rehearse; present on 9 Jan

### Part B: Journal paper

1. You: confirm the main contribution (default: when severity prediction helps, given that triagers keep the reporter's severity; flagging severities that will change; drift)
2. You: confirm the journal (default: Journal of Systems and Software); collect its author guidelines
3. Literature check for novelty: severity changes after filing, reassignment, drift in triage models, LLM severity prediction
4. Keep it separate from the EMSE paper: new research questions, data reuse stated, EMSE work cited
5. Freeze results from Part A steps 2-8, with the paired tests
6. Paper figures in the journal's sizes
7. Write the draft: abstract, introduction, related work, study design, results, discussion, threats, conclusion
8. Statements: data availability (repository and Zenodo), use of AI, competing interests, author contributions
9. Check every reference (real paper, correct DOI) and every number (against results files)
10. Mock review and fixes
11. You: review with the guide and co-authors
12. Overlap check against the EMSE paper and the project report
13. You: title page, funding statement, cover letter
14. You: submit after the EMSE decision

## Rules carried over from the EMSE study

1. Deduplicate before any split; split by time; the leakage assertions must pass.
2. Tune only on validation data that precedes the test period.
3. Every compared method predicts the same test rows; paired bootstrap per pair, Wilcoxon over windows or folds,
   Holm correction across pairs.
4. Every number in the report and paper comes from a results file written by a script in this repository
   (`results/FINDINGS.md` is generated from them).
