# Files copied from the Kaggle notebooks' outputs

Downloaded on 2026-12-17 from the notebooks' Output tabs (`ext_results.zip` of notebook 08, `ext_results_09.zip`,
`ext_results_10.zip`, `ext_results_11.zip`). Every `summary.json` already in this folder was compared with the one in
the zip and is identical apart from the added `_source` note.

| File here | From |
|---|---|
| drift_bugsrepo/windows.csv | 08 - Bugzilla History and Drift: ext_results/drift_bugsrepo/windows.csv (11 windows x 4 strategies) |
| drift_bugsrepo/predictions.npz | same notebook: per-report predictions of each strategy |
| labels_bugsrepo/test_predictions.npz | 09 - BugsRepo Labels and Model: ext_results/label_study_bugsrepo/test_predictions.npz |
| llm_bugsrepo/predictions.npz, logprobs/*.npy | 10 - Small LLMs vs oUc: per-report predictions and answer log-probabilities |
| lora_bugsrepo/predictions.npz | 11 - LoRA LLM vs oUc: per-report predictions and probabilities |
| ../app/backend/artifacts/bugsrepo.joblib | 09: ext_results/artifacts/bugsrepo.joblib, re-saved with scikit-learn 1.9.1 (see bugsrepo.json "provenance") |
