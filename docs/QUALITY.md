# Quality: performance and security

Measured by `scripts/perf_security.py` on 2026-12-16 (2 CPUs, Python 3.13.18, scikit-learn 1.9.1). Raw numbers: `results/quality/perf_security.json`. The server ran with one worker on SQLite, loaded with the 5,000-report MSR history replay.

## Model

- Model file 6.3 MB, loads in 0.71 s.
- One prediction with its explanation and similar reports: median 9.62 ms, 95th percentile 12.68 ms.
- In batches (imports): 1.34 ms per report with explanations (5,000 reports in 6.7 s); 0.016 ms per report for the level alone (monitoring, retraining checks).

## Server

- Starts in 2.1 s; memory 231.2 MB after start, 545.3 MB after the tests.
- Replaying 5,000 reports (import, predict, record decisions): 10.8 s.

| Request | n | median ms | 95th pct ms | max ms |
|---|---|---|---|---|
| Predict (one user) | 300 | 12.19 | 16.76 | 26.47 |
| Submit a report | 100 | 26.26 | 32.6 | 59.69 |
| Triage queue | 50 | 33.82 | 40.45 | 48.86 |
| Search reports | 50 | 21.24 | 26.12 | 28.16 |
| Open a report | 50 | 5.09 | 7.0 | 9.51 |
| Dashboard (5,000 reports) | 15 | 528.69 | 584.71 | 599.18 |
| Drift monitor (5,000 reports) | 10 | 596.07 | 664.05 | 664.05 |

| Concurrent predictions | requests/s | median ms | 95th pct ms | errors |
|---|---|---|---|---|
| 4 users at once | 107.9 | 35.48 | 50.33 | 0 |
| 8 users at once | 99.6 | 79.42 | 105.84 | 0 |

- CSV import of 9,998 reports (1.24 MB): 16.7 s, 600.4 reports/s, each predicted and stored.
- Importing the same file again: 0 new, 9,998 skipped as duplicates, in 0.1 s.

## Security checks

16 of 16 passed.

| Check | Result |
|---|---|
| every protected route (37) refuses requests without a token (401) | passed |
| reporters get 403 on every triager/admin route | passed |
| triagers get 403 on every admin-only route | passed |
| a token with a changed signature is refused | passed |
| an unsigned token (alg none) is refused | passed |
| a token claiming admin with a wrong key is refused | passed |
| a reporter's report list holds only their own reports | passed |
| a reporter cannot open another user's report | passed |
| SQL-injection strings in search return normally and leak nothing | passed |
| SQL-injection strings at sign-in are refused, not errors | passed |
| HTML in a report is stored as text and never inserted as HTML (no dangerouslySetInnerHTML) | passed |
| security headers on every page (CSP without inline scripts, nosniff, frame DENY, no-referrer) | passed |
| passwords are stored only as salted PBKDF2-SHA256 hashes (240,000 iterations); no plain text in the database | passed |
| password guessing is stopped: after 5 failures the account is locked for 15 minutes (429), even with the right password | passed |
| uploads over 50 MB are refused (413) | passed |
| a deactivated user's existing token stops working at once | passed |

## Dependencies

- Python packages (`pip-audit` on `app/requirements.txt`): No known vulnerabilities found
- JavaScript packages (`npm audit --omit=dev`): found 0 vulnerabilities

## Known limits

- Tokens last 8 hours and are not revoked when a password changes (deactivating a user does cut access at once).
- The sign-in lock-out counter is kept in memory, so it resets when the server restarts and is per server process.
- SQLite suits one server process; for several workers or many users use PostgreSQL (`DATABASE_URL`).
- Bugzilla and GitHub imports call the configured servers; only admins can set a project's server, and only https addresses.
