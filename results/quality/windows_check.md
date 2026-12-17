# Step 20: test on a real Windows laptop (2026-12-17)

Windows x64 laptop, Chrome; project downloaded from GitHub as a ZIP and started with `run_windows.bat`
(first run: packages installed into `.venv`, demo data loaded).

| Check | Result |
|---|---|
| Server starts, `/api/health` | ok |
| Web app loads | **failed on the first try: blank page.** The Windows registry mapped `.js` to `text/plain`; Python's `mimetypes` used it, and Chrome refused the module script (the app sends `X-Content-Type-Options: nosniff`). Fixed in commit 4b07002 (fixed MIME types in `triage/main.py`) with a regression test; after re-extracting the ZIP the app loads. |
| Prediction preview (example 1) | prediction, confidence, second-look note and words shown |
| Triager pages: queue, dashboard, reports, import, models, drift monitor, reporter vs triager | all load, no error messages, no JavaScript errors |
| Admin pages: users, projects and data sources, settings, audit log; My account | all load |
| API docs `/docs` | served from the app (no internet needed) |
| Retraining from the Models page | finished in 154.8 s; hold-out check passed with the same figures as on Linux: Macro-F1 0.5672 vs 0.5361, difference +0.0311 [0.0038, 0.0633], p = 0.02 |
