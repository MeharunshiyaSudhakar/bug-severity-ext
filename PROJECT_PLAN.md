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

### Part A: Project (complete triage system; final review on 9 Jan)

Research results
1. Code base, tests, repository - done
2. MSR 2013: reporter's severity vs final severity; drift and retraining - done
3. BugsRepo: Bugzilla histories of 71,879 defects; drift and retraining (Kaggle nb08) - done
4. BugsRepo: reporter's severity vs final severity; production model (Kaggle nb09) - done
5. Outputs of nb08-nb11 downloaded from Kaggle (through your Chrome) and added to the repository - done
6. LLM comparison: zero-shot and few-shot (nb10), LoRA fine-tune (nb11), same test reports and tests - done

System design and build
7. Requirements, use cases, architecture, database (ER) and API design - done
8. Database and back-end core (reports, predictions, triager decisions, model versions, drift snapshots, audit log) - done
9. Login and roles: reporter, triager, admin - done
10. Report intake: web form, CSV import, Bugzilla import, GitHub Issues import - done
11. Prediction service: severity, confidence, explanation, similar reports, second-look flag, model version stored - done
12. Triage queue: triager accepts or changes the severity; decisions saved as feedback - done
13. Model management: versions with metrics, retraining from stored data, check on the latest quarter before activation, rollback - done
14. Drift monitor: accuracy against triager decisions over time, vocabulary change, alert and retrain suggestion - done
15. Analytics dashboard: volumes, severity mix, model-triager agreement, time to triage - done
16. Admin pages: users, projects, data sources, settings - done

Quality and delivery
17. Tests: unit, API, end-to-end UI, model (leakage and reproducibility) - done
18. Performance and security checks - done
19. Packaging: Docker Compose and a one-click Windows start - done
20. You: install and run it on your laptop; report problems - done (Windows laptop, 2026-12-17; see results/quality/windows_check.md)
21. User manual, API documentation, architecture and ER diagrams, screenshots - done
22. You: send the 8th-semester report template (or 7TH_SEM.docx)
23. Project report in the college format
24. You: guide review; certificates, acknowledgements, signatures
25. Slides and a recorded demo video
26. Final checks: every number against the results files; you: college plagiarism check; rehearse
27. You: final review on 9 Jan

### Part B: Journal paper (IEEE Access; draft in paper/ieee_access)

1. [done] You: confirm the main contribution (chosen: research + system; default was: when severity prediction helps, given that triagers keep the reporter's severity; flagging severities that will change; drift)
2. [done] You: confirm the journal (IEEE Access dropped: APC too high; now Journal of Systems and Software, subscription route, no fee; draft in paper/jss)
3. [done] Literature check for novelty: severity changes after filing, reassignment, drift in triage models, LLM severity prediction
4. [done] Keep it separate from the EMSE paper: new research questions, data reuse stated, EMSE work cited
5. [done] Freeze results from Part A steps 2-8, with the paired tests (plus results/paper_ieee, results/system_case)
6. [done] Paper figures in the journal's sizes (scripts/make_paper_figures.py)
7. [done] Write the draft: abstract, introduction, related work, study design, results, discussion, threats, conclusion
8. [part] Statements: data availability and use of AI written; competing interests, author contributions and funding still to add
9. [done] Check every reference (real paper, correct DOI) and every number (against results files): paper/ieee_access/numbers_check.md
10. [done] Mock review and fixes (own pass; guide review is step 11)
11. You: review with the guide and co-authors
12. [part] Overlap check against the EMSE paper (1.0% of words in shared 8-word runs); project report not written yet
13. You: title page, funding statement, cover letter
14. You: submit after the EMSE decision

## Rules carried over from the EMSE study

1. Deduplicate before any split; split by time; the leakage assertions must pass.
2. Tune only on validation data that precedes the test period.
3. Every compared method predicts the same test rows; paired bootstrap per pair, Wilcoxon over windows or folds,
   Holm correction across pairs.
4. Every number in the report and paper comes from a results file written by a script in this repository
   (`results/FINDINGS.md` is generated from them).
