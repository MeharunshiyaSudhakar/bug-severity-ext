# Severity Triage System — user manual

Version 1.0, December 2026. For reporters, triagers and administrators. Technical design: `docs/DESIGN.md`. API
reference: `docs/API.md`. Quality measurements: `docs/QUALITY.md`.

**Contents**

1. [What the system does](#1-what-the-system-does)
2. [Starting the system](#2-starting-the-system)
3. [Signing in, roles and your account](#3-signing-in-roles-and-your-account)
4. [Reporters: submitting a report and reading the prediction](#4-reporters-submitting-a-report-and-reading-the-prediction)
5. [Triagers: the triage queue](#5-triagers-the-triage-queue)
6. [Triagers: reports, filters and imports](#6-triagers-reports-filters-and-imports)
7. [Triagers: dashboard](#7-triagers-dashboard)
8. [Triagers: drift monitor and research results](#8-triagers-drift-monitor-and-research-results)
9. [Admins: model versions and retraining](#9-admins-model-versions-and-retraining)
10. [Admins: users, projects, settings and audit log](#10-admins-users-projects-settings-and-audit-log)
11. [The API](#11-the-api)
12. [Data, backups and resetting](#12-data-backups-and-resetting)
13. [Troubleshooting](#13-troubleshooting)
14. [Glossary](#14-glossary)

---

## 1. What the system does

Bug reports arrive by the web form, by CSV upload, or by import from a Bugzilla server or a GitHub repository. Each
report gets a **predicted severity** (low, medium or high) the moment it arrives, with:

* a **confidence** level and how often predictions at that confidence were right on validation data;
* the **words** that pushed the prediction up or down;
* the most **similar past reports** and their final severities;
* when the reporter gave a severity, a **second-look flag** for reports whose severity triagers are likely to change.

A **triager** works through a queue of new reports, most urgent first, and accepts or changes each severity. Those
decisions are stored as feedback. The **drift monitor** compares the model's predictions with the decisions month by
month and raises alerts when the model gets worse or the vocabulary changes. An **admin** can then **retrain** the
model on the decisions; the new version is checked on the newest quarter against the active model before anyone can
activate it, and can be rolled back.

The model is the calibrated ordinal classifier (oUc) from our leak-free study. Every quality figure the system shows
comes from a stored evaluation, never typed by hand.

## 2. Starting the system

### Windows (one click)

1. Install **Python 3.12 or newer** from https://www.python.org/downloads/. On the first installer screen tick
   **"Add python.exe to PATH"**. (Python 3.11 or older will not work: the pinned numpy needs 3.12.)
2. Get the project folder (clone the repository, or download it from GitHub as a ZIP and extract it).
3. Double-click **`run_windows.bat`** in the project folder.
   * The **first run** creates a private Python environment in `.venv`, installs the packages (a few minutes, needs
     internet) and loads the demo data: three demo users and 5,000 real reports from the MSR 2013 data set, replayed
     with their real final severities as the triagers' decisions.
   * **Later runs** start in a few seconds.
4. Your browser opens **http://localhost:8000**. Keep the black window open while you use the system; close it to stop.

### Linux or macOS

```bash
./start.sh                 # first run installs and loads the demo data; then open http://localhost:8000
PORT=8080 ./start.sh       # on another port
```

### Docker

```bash
docker compose up --build                     # http://localhost:8000, data kept in the volume "triage-data"
docker compose --profile postgres up --build  # also a copy on PostgreSQL at http://localhost:8001
```

Copy `.env.example` to `.env` first to set your own admin account (`TRIAGE_ADMIN_EMAIL`, `TRIAGE_ADMIN_PASSWORD`), a
signing key (`TRIAGE_SECRET`), or to start without demo data (`TRIAGE_DEMO=0`).

### Demo accounts

| E-mail | Password | Role |
|---|---|---|
| `admin@demo.local` | `demo1234` | admin |
| `triager@demo.local` | `demo1234` | triager |
| `reporter@demo.local` | `demo1234` | reporter |

These are for demonstrations on your own computer only. For real use, create your own admin (section 3) and
deactivate the demo users on the Admin page.

## 3. Signing in, roles and your account

![Sign-in page](screens/01_sign_in.png)

Enter your e-mail and password and press **Sign in**. You stay signed in for 8 hours (the person who runs the server can change
this with the `TRIAGE_TOKEN_HOURS` environment variable); after that the system asks you to sign in again.

After **5 failed attempts** for the same e-mail address within 15 minutes, further attempts are refused for the rest
of those 15 minutes. This slows down password guessing; wait, then try again.

**Roles.** Each user has one role. The tabs you see depend on it.

| Role | Tabs | Can |
|---|---|---|
| Reporter | Submit report, Reports | submit reports; see their own reports and predictions |
| Triager | + Triage queue, Dashboard, Import, Models (read), Drift monitor, Reporter vs triager | everything a reporter can; see all reports; import; decide severities |
| Admin | + Admin, and the buttons on Models | everything a triager can; users, projects, settings, audit log; retrain, activate, reject, roll back models |

**Your account.** Click your name at the top right to open **My account** and change your password (at least 8
characters, with letters and digits).

![My account](screens/16_account.png)

**The first admin** of a new installation is created on the command line (it asks for the password):

```bash
cd app/backend
python -m triage.cli create-admin --email you@college.edu --name "Your Name"
```

The same command resets the password of an existing account and makes it an admin, which is also the way back in if
every admin has forgotten their password.

## 4. Reporters: submitting a report and reading the prediction

![Submitting a report](screens/02_reporter_submit.png)

On **Submit report**:

1. Choose the **project**.
2. Write a **title** (at least 3 characters) and, if you can, a **description**: steps to reproduce, what you expected,
   what happened.
3. Optionally give the **component** and **your severity** (the tracker's terms: trivial, minor, normal, major,
   critical, blocker, or S1–S4).
4. Press **Submit report**. The report is saved and predicted at once. **Preview only** shows the prediction without
   saving anything. The links *example 1* and *example 2* fill in sample reports.

**Reading the prediction** (right-hand side):

* The coloured label is the **predicted severity**: low, medium or high.
* **Confidence** is low, medium or high, followed by how often the model was right *at that confidence* on validation
  data it did not train on. In the shipped model, high-confidence predictions were right 82% of the time.
* If you gave a severity, a box says whether the model agrees. A **yellow box** is the **second-look flag**: reports
  like this one often have their severity changed by triagers.
* **Pushed toward higher / lower** lists the words that moved the prediction, at the decision boundary that set it
  (low | medium or medium | high).
* **Similar past reports** are the closest in wording among the model's 30,000 most recent training reports, with
  their final severities and a similarity between 0 and 1.

![My reports](screens/03_reporter_my_reports.png)

On **Reports** a reporter sees only their own reports. Click a row to see its prediction and, once triaged, the
severity the triager decided.

## 5. Triagers: the triage queue

![Triage queue](screens/05_triager_queue.png)

**Triage queue** lists every report that has no decision yet, most urgent first: predicted **high** first, then
reports with the **second-look flag** (orange dot), then the oldest. Choose a project at the top right to narrow it.

For the selected report:

* **Accept** takes the model's severity; **Set low / medium / high** records another one. You may add a comment.
* The decision is saved with whether it agreed with the model, and the next report opens.
* Keyboard: **A** accept, **1 / 2 / 3** set low / medium / high, **J / K** next / previous report.

Decisions are the system's feedback: the dashboard, the drift monitor and retraining all use them. A decided report can
be put back in the queue with **Reopen** (on the Reports page).

## 6. Triagers: reports, filters and imports

![Reports filtered to second-look reports](screens/06_triager_reports_flagged.png)

**Reports** shows all reports with filters for project, predicted level, status (new or triaged), the second-look flag
and a text search (title, description or id), 20 per page. Click a row for the full prediction; triagers can decide
or reopen it there too.

### Importing reports

![Import page after a CSV upload](screens/04_triager_import.png)

Choose the project at the top, then one of three sources. Every import is listed under **Import history** with its
counts. Reports already in the project (same id) are **skipped**, so importing the same file or date range twice is
safe. Every imported report is predicted at once.

**CSV file.** UTF-8, first row = column names. Only `title` is required. Recognised columns (other names in brackets):

| Column | Meaning |
|---|---|
| `title` (summary, short_desc) | one-line summary, at least 3 characters |
| `description` (body, text) | full text |
| `component` | component or area |
| `severity` (reporter_severity, bug_severity) | the reporter's severity, e.g. minor, normal, major, S2 |
| `id` (external_id, bug_id, report_id) | the tracker's id; used to skip duplicates |
| `created_at` (filed_at, creation_time) | filing date and time, e.g. 2026-12-01T09:15:00Z |

A sample with 8 reports is in `docs/samples/sample_reports.csv`. Files up to 50 MB (about 50,000 reports) are accepted.

**Bugzilla.** Imports public defects of a product (and optionally one component) filed in a date range, up to *Max*
reports, from the project's Bugzilla server (bugzilla.mozilla.org unless an admin set another one for the project).
Needs internet access from the server.

**GitHub Issues.** Imports issues (not pull requests) of a repository `owner/name`, optionally since a date and by
state. Labels such as `component: …` or `area: …` become the component, and severity labels become the reporter's
severity. A personal access token is only needed for private repositories or to avoid GitHub's rate limit; it is used
for that one request and **never stored**.

## 7. Triagers: dashboard

![Dashboard](screens/07_dashboard.png)

The **Dashboard** (all projects, or one) shows:

* **Totals**: reports, reports waiting for triage (how many predicted high and how many flagged), how often the model
  agreed with the triager (and within one level), and the median time from filing to decision. Replayed history is
  left out of the time to triage, because its decision times come from the original tracker.
* **Reports per month (or week), by source.** A dashed line marked ⋯ stands for a long stretch with no reports; the
  note under the chart gives its dates.
* **Severity mix** of predictions and of decisions, and the **predicted vs decided** table: the diagonal (green) is
  agreement; off-diagonal cells show which mistakes the model makes.
* **Second-look flag**: of the triaged reports filed with a severity, how many triagers changed, how many the flag
  marked, the flag's precision (marked reports that were changed) and recall (changes it caught).
* **By triager** and **top components**: decisions, agreement and share decided high.

## 8. Triagers: drift monitor and research results

![Live drift monitor](screens/08_drift_live.png)

**Drift monitor → Live monitor** follows the served predictions against the triagers' decisions per month (an admin can
switch to quarters). For each period it shows the agreement, the **Macro-F1** with a 95% confidence band, the share of
**unknown words** (words the model's vocabulary does not contain) and the share of high severity.

The **baseline** is the average of the serving model's first three periods. A period raises an alert when:

| Alert | Condition (defaults; change them in Admin → Settings) |
|---|---|
| accuracy | Macro-F1 more than 0.05 below the baseline **and** the whole 95% interval below the baseline, so one noisy month does not raise an alarm |
| vocabulary | unknown words more than 5 points above the baseline |
| mix | the decided severities move more than 0.10 (total variation) away from the baseline mix |

When the last periods are flagged and there are enough triaged reports newer than the active model's training data,
the monitor **suggests retraining** (yellow box). **Save snapshot** stores the current figures per period.

![Research study: drift and retraining](screens/09_drift_study.png)

**Research study** shows the results of our drift experiment (BugsRepo, Mozilla 2022–2024, or MSR 2013): Macro-F1 per
quarter for four strategies (never updated, recalibrated thresholds, retrained on a recent window, retrained on all
history) and the paired statistical tests. These figures come from `results/drift_*/`.

![Reporter vs triager](screens/10_reporter_vs_triager.png)

**Reporter vs triager** shows how often triagers keep the reporter's severity, which changes they make, how well the
reporter's severity and the text model predict the final severity, and how well the change detector finds the reports
that will be changed (from `results/labels_*/`).

## 9. Admins: model versions and retraining

![Model versions](screens/11_models.png)

**Models** lists every model version: its status, the data it learned from and was tested on, its test Macro-F1 or
hold-out check, and when it was created and activated. Click a version for details: the model settings, how reliable
each confidence level was on validation data, and the second-look detector.

Two models ship with the system: **msr2013** (Eclipse and Mozilla, 2006–2012; active by default) and **bugsrepo**
(Mozilla, 2021–2024).

**Retrain from triaged reports** (admins) trains a new version in the background (about half a minute for the demo
data):

1. Training data = the base (historic) data plus every triaged report, labelled with its latest decision.
2. The triaged reports of the newest 91 days are **held out**.
3. A challenger is trained, with the study's leak-free protocol, only on data from before the hold-out, and compared
   with the active model on the hold-out (Macro-F1 with a 95% interval and a p-value).
4. The version is saved as a **candidate** marked *passed the hold-out check* (its Macro-F1 is at least the active
   model's) or *did not beat the active model*. Its final form is refitted on all data.

Then:

* **Activate** makes a candidate that passed the active model. Untriaged reports are predicted again with it.
* **Activate anyway** is offered for a candidate that did not pass, after a confirmation.
* **Reject** marks a candidate as not to be used.
* **Roll back** returns to the previously active version.

Nothing is ever activated automatically. Training settings (hold-out length, minimum sizes, whether to use the base
data, the pass margin) are in Admin → Settings.

## 10. Admins: users, projects, settings and audit log

![Users](screens/12_admin_users.png)

**Users**: create users with a role and a first password; change a user's role; untick **Active** to stop a user from
signing in (their reports and decisions stay); **Set password** for a user who forgot theirs. You cannot demote or
deactivate yourself, so the system always keeps an admin. The account *History replay* belongs to the demo data; it is
inactive, so it cannot sign in.

![Projects and data sources](screens/13_admin_projects.png)

**Projects and data sources**: a project is one product of a tracker. Its key and name, its tracker (manual, bugzilla,
github), and for Bugzilla the product and server address (https only), for GitHub the repository. Click a project to
edit it; the Import page uses these values.

![Settings](screens/14_admin_settings.png)

**Settings** (a value must have the setting's type and must not be negative; `drift_period` is month or quarter):

| Setting | Default | Meaning |
|---|---|---|
| `retrain_holdout_days` | 91 | days of the newest triaged reports held out to check a retrained model |
| `retrain_min_holdout` | 50 | fewest held-out reports needed for the check (otherwise the check is skipped and says so) |
| `retrain_min_decisions` | 200 | fewest triaged reports needed to retrain without the base data |
| `retrain_use_base_data` | yes | train on the base data plus triaged reports (not triaged reports alone) |
| `retrain_promote_margin` | 0 | a candidate passes if its Macro-F1 ≥ the active model's minus this |
| `retrain_repredict_on_activate` | yes | predict untriaged reports again when a model is activated |
| `drift_period` | month | drift periods: month or quarter |
| `drift_min_reports` | 30 | fewest triaged reports for a period to count |
| `drift_alert_drop` | 0.05 | accuracy alert threshold (Macro-F1 below baseline) |
| `drift_alert_oov_rise` | 0.05 | vocabulary alert threshold (rise in the share of unknown words) |
| `drift_alert_mix_shift` | 0.10 | severity-mix alert threshold (total variation) |
| `queue_page_size` | 100 | reports loaded at a time in the triage queue |

![Audit log](screens/15_admin_audit.png)

**Audit log**: every sign-in (and blocked attempt), submission, import, decision, model change, user and project change
and setting change, with who did it and when. Filter by action; newest first, 50 per page.

## 11. The API

Everything the web pages do is available as a JSON API under `/api`. While the server runs, **http://localhost:8000/docs**
is an interactive page where you can try each call (it works without internet). The full reference with an example
session is in `docs/API.md`.

![Interactive API documentation](screens/17_api_docs.png)

## 12. Data, backups and resetting

| Where | What |
|---|---|
| `app/backend/triage.db` (laptop) or the `triage-data` volume (Docker) | the database: users, projects, reports, predictions, decisions, model versions, settings, audit log |
| `app/backend/.secret_key` (or the volume) | the key that signs sign-in tokens; keep it private |
| `app/backend/artifacts/` (or the volume's `artifacts/`) | model files; retrained versions are added here |

**Backup**: stop the server and copy `triage.db`, `.secret_key` and `artifacts/` (or back up the Docker volume). With
PostgreSQL, use `pg_dump`.

**Reset the demo**: stop the server, delete `app/backend/triage.db`, start again; the first run loads the demo data again.

## 13. Troubleshooting

| Problem | What to do |
|---|---|
| The page stays blank (Windows) | you have an older copy: download the current ZIP and extract it over the old folder (fixed in December 2026), then press Ctrl+F5 |
| "Python 3.12 or newer is needed" | install Python 3.12+ with "Add python.exe to PATH" ticked, then run the start file again |
| The first run stopped while installing | check the internet connection; delete the `.venv` folder and run the start file again |
| "address already in use" / the page does not open | another program uses port 8000: start with another port (`set PORT=8080` before `run_windows.bat`, or `PORT=8080 ./start.sh`) |
| "too many failed sign-ins" | wait 15 minutes, or ask an admin to set a new password |
| Every admin forgot the password | `python -m triage.cli create-admin --email … --name …` in `app/backend` (section 3) |
| "Your session ended" | the 8-hour sign-in expired; sign in again |
| Bugzilla or GitHub import fails | the server needs internet access to that site; for GitHub, a token avoids the rate limit; the error is shown in Import history |
| CSV import says it needs a 'title' column | the first row must hold column names and one of them must be `title` (or `summary`) |
| Retraining "skipped" the check | fewer held-out triaged reports than `retrain_min_holdout`; triage more reports or lower the setting |
| The drift monitor says there is not enough data | each period needs `drift_min_reports` triaged reports |

## 14. Glossary

* **Severity levels.** low = trivial and minor; medium = normal; high = major, critical and blocker (S4 → low, S3 →
  medium, S1 and S2 → high).
* **oUc.** The model: TF-IDF word and word-pair features with two ordinal linear SVMs ("above low?", "above
  medium?") whose decision thresholds are tuned on validation data.
* **Macro-F1.** The average of the F1 score of the three levels, so the rare high level counts as much as the common
  medium level. 1 is perfect.
* **QWK.** Quadratic weighted kappa: agreement that punishes low↔high mistakes more than one-level mistakes.
* **MAE.** Mean absolute error in levels (0 = always right; a low↔high mistake counts 2).
* **Hold-out check.** Comparing a new model with the active one on the newest triaged reports, which neither saw in
  training.
* **Drift.** A change over time in the reports (new words, new products) or in how severities are given, which makes a
  fixed model less accurate.
* **Unknown words (OOV).** Words in new reports that are not in the model's vocabulary.
* **Second-look flag.** Raised by the change detector when a report's filed severity is likely to be changed by a
  triager.
