# Quality: performance and security

Measured by `scripts/perf_security.py` on 2026-12-17 (2 CPUs, Python 3.13.18, scikit-learn 1.9.1). Raw numbers: `results/quality/perf_security.json`. The server ran with one worker on SQLite, loaded with the 5,000-report MSR history replay.

## Model

- Model file 6.2 MB, loads in 0.51 s.
- One prediction with its explanation and similar reports: median 7.73 ms, 95th percentile 9.07 ms.
- In batches (imports): 0.9 ms per report with explanations (5,000 reports in 4.49 s); 0.012 ms per report for the level alone (monitoring, retraining checks).

## Server

- Starts in 2.1 s; memory 230.9 MB after start, 544.0 MB after the tests.
- Replaying 5,000 reports (import, predict, record decisions): 7.7 s.

| Request | n | median ms | 95th pct ms | max ms |
|---|---|---|---|---|
| Predict (one user) | 300 | 7.89 | 10.74 | 16.24 |
| Submit a report | 100 | 16.37 | 22.64 | 58.0 |
| Triage queue | 50 | 24.41 | 28.48 | 41.16 |
| Search reports | 50 | 15.44 | 17.49 | 37.91 |
| Open a report | 50 | 2.69 | 3.91 | 5.08 |
| Dashboard (5,000 reports) | 15 | 375.72 | 427.58 | 433.22 |
| Drift monitor (5,000 reports) | 10 | 474.79 | 518.64 | 518.64 |

| Concurrent predictions | requests/s | median ms | 95th pct ms | errors |
|---|---|---|---|---|
| 4 users at once | 169.0 | 22.09 | 31.78 | 0 |
| 8 users at once | 157.1 | 50.12 | 71.9 | 0 |

- CSV import of 9,998 reports (1.24 MB): 11.7 s, 852.4 reports/s, each predicted and stored.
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
