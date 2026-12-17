# Where every number in the IEEE Access draft comes from

All paths are in the repository (`bug-severity-ext`). A script compared all 387 numbers in the manuscript body with the
values in these files; the only numbers without a match are 0.037 (Kanatov et al.), 9.19 (Xia et al.), both quoted
from the papers, and 281,723 (= 210,116 + 71,607).

| Where in the paper | Numbers | Source |
|---|---|---|
| Table I, Sec. III-A | report counts, class mix, splits, test periods, share filed | `results/labels_msr2013/summary.json`, `results/labels_bugsrepo/summary.json` (`data_report`, `n`, `leakage`, `coverage`); test-period dates also in `app/backend/artifacts/*.json` |
| Sec. V-A text | 95.2% / 97.3% kept, 10,137 and 1,095 changed, up/down, 0.5 and 14.5 days, 80% / 60% within 30 days | `results/labels_*/summary.json` → `filing_vs_final` |
| Table II, Fig. 4, Sec. V-A | Macro-F1, QWK on all test reports; +0.001 and +0.007 with CIs and p | `results/labels_*/summary.json` → `test_metrics`, `paired_bootstrap` |
| Table II, Fig. 4, Sec. V-A | filed / not-filed columns, 47.4%, final mix, 0.405 vs 0.279, +0.126 [0.112, 0.140], QWK 0.164, accuracy 72.1% / 65.3% | `results/paper_ieee/rq1_filed_unfiled.json` (made by `scripts/rq1_filed_unfiled.py`) |
| Sec. V-A | change detector AP, CIs, base rates, top-5% precision/recall | `results/labels_*/summary.json` → `change_detector` |
| Table III, Fig. 5, Sec. V-B | pooled metrics, paired differences, windows better/worse, Holm p | `results/drift_*/summary.json` → `pooled`, `paired` |
| Fig. 5, Sec. V-B | per-quarter Macro-F1, high-severity share, OOV, last-quarter 0.490 / 0.546 | `results/drift_*/windows.csv` |
| Sec. III-D | 730 / 365 days, 200-report minimum | `results/drift_*/summary.json` → `args`; `ext/drift.py` (`min_test`) |
| Table IV, Fig. 6, Sec. V-C | prompted Qwen2.5 metrics, differences vs oUc, Holm p, run times, sample mix | `results/llm_bugsrepo/summary.json` |
| Table IV, Fig. 6, Sec. V-C | LoRA metrics, recalls, differences, 2,165,376 parameters, 3,004 s | `results/lora_bugsrepo/summary.json` |
| Table IV note, abstract | oUc trains in 58.3 s | `app/backend/artifacts/bugsrepo.json` → `trained_seconds` |
| Sec. IV-C | 61% / 77% / 82% reliability by confidence | `app/backend/artifacts/msr2013.json` → `reliability_by_confidence` |
| Fig. 7, Sec. V-D | replay 5,000 / 4,960 / 6.1 s, monthly monitor values, baselines, alerts, suggestion, pooled 79.7% and 0.550 | `results/system_case/summary.json` (made by `scripts/system_case_study.py`) |
| Sec. V-D | 11.3% to 12.3% of each quarter's reports in the replay sample | computed from `app/backend/demo/msr2013_replay.csv.gz` against `results/drift_msr2013/windows.csv` (n_test per quarter) |
| Table V, Sec. V-D | hold-out 624 from 2012-09-17, 172,272 older reports, 4,850 triaged, challenger vs champion, +0.0311 [0.0038, 0.0633], p = 0.02, 27.2 s | `results/system_case/summary.json` → `retraining` |
| Sec. V-D | 154.8 s on the Windows laptop, same check figures | `results/quality/windows_check.md` |
| Table VI, Sec. V-D | latency, throughput, import rate, memory, 16/16 security checks | `results/quality/perf_security.json` |
| Sec. IV, Table VI | 39 endpoints, 50 tests | `docs/api/openapi.json`; `python -m pytest -q` (50 passed, 2026-12-17) |
| Sec. IV-D, IV-E | alert thresholds, 30 reports, 91 days, 50-report minimum hold-out, margin 0 | `app/backend/triage/services/settings_store.py`, `services/drift.py`, `services/retrain.py` |

Overlap with the EMSE manuscript: 50 of 5,131 words (1.0%) lie in 8-word sequences shared with it (dataset names and
counts, the severity mapping and one sentence on the leak-free protocol).
