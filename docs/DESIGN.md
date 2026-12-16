# Severity Triage System — design

Version 1.0 (December 2026). Scope: the complete system built in the 8th-semester project. The research results the
system relies on are in `results/FINDINGS.md`.

## 1. Problem and goal

Bug trackers receive many reports a day. A triager has to read each one and decide how severe it is. Our studies show
two facts the system is built around:

* On Mozilla's current tracker (BugsRepo, 2021–2024) **43.7% of defects arrive with no severity**; a triager sets it
  later. A model that predicts the severity from the text is directly useful for these reports.
* When the reporter does give a severity, triagers keep it most of the time (95.2% on MSR 2013). The useful help there
  is to **flag the few reports whose severity is likely to be changed**.
* A model trained once loses accuracy over time; **retraining every quarter** beat the never-updated model in every
  BugsRepo quarter where the two differed (10 quarters) and in 18 of 20 quarters on MSR 2013.

Goal: a web system where reports come in (typed, uploaded or imported from a tracker), get a predicted severity with an
explanation, are confirmed or corrected by a triager, and where those decisions are used to monitor and retrain the
model.

## 2. Users and roles

| Role | Can |
|---|---|
| Reporter | sign in; submit reports; see their own reports and the prediction |
| Triager | everything a reporter can; see all reports of a project; import reports; accept or change severities (triage queue) |
| Admin | everything a triager can; manage users and projects; manage model versions, retraining and settings |

## 3. Functional requirements

| ID | Requirement | Step |
|---|---|---|
| F1 | Users sign in with e-mail and password; every API call except login and health needs a valid token | 9 |
| F2 | Admins create users, set roles and deactivate users; the first admin is created from the command line | 9 |
| F3 | Admins create projects (a product of a tracker) | 10 |
| F4 | Reporters submit a report through a web form (title, description, component, own severity) | 10 |
| F5 | Triagers upload a CSV of reports | 10 |
| F6 | Triagers import reports from Bugzilla (product, component, date range) | 10 |
| F7 | Triagers import issues from a GitHub repository | 10 |
| F8 | Every new report is predicted on arrival; the prediction, its model version and explanation are stored | 10–11 |
| F9 | Triage queue: reports without a decision, most urgent first (predicted high, then flagged) | 12 |
| F10 | A triager accepts or changes the severity; the decision is stored as feedback | 12 |
| F11 | Model versions with their test metrics; retrain; check on the latest quarter before activation; rollback | 13 |
| F12 | Drift monitor: model–triager agreement per period, vocabulary change, alert below a threshold | 14 |
| F13 | Dashboard: volumes, severity mix, agreement, time to triage | 15 |
| F14 | Audit log of sign-ins, imports, decisions and model changes | 8–16 |

## 4. Non-functional requirements

| ID | Requirement |
|---|---|
| N1 | Prediction in under 200 ms per report on a laptop CPU |
| N2 | Import of 10,000 reports in under 2 minutes (excluding network time) |
| N3 | Passwords stored only as salted PBKDF2-SHA256 hashes; tokens expire (default 8 h) |
| N4 | Leak-free model training: deduplication, time-ordered split, tuning on validation only (same rules as the study) |
| N5 | Runs on Windows, macOS and Linux with Python 3.10+; SQLite by default, PostgreSQL through `DATABASE_URL` |
| N6 | Every number shown about model quality comes from a stored evaluation, not typed by hand |

## 5. Use cases

```mermaid
flowchart LR
  R([Reporter]) --> UC1[Submit report]
  R --> UC2[See prediction]
  T([Triager]) --> UC3[Import reports<br/>CSV / Bugzilla / GitHub]
  T --> UC4[Triage queue:<br/>accept or change severity]
  T --> UC5[Drift monitor & dashboard]
  A([Admin]) --> UC6[Manage users & projects]
  A --> UC7[Retrain / activate / roll back model]
  UC1 --> P[(Prediction service)]
  UC3 --> P
  UC4 --> F[(Feedback store)]
  F --> UC7
```

## 6. Architecture

```mermaid
flowchart TB
  subgraph Browser
    UI[React single-page app<br/>login · submit · queue · import · dashboards · admin]
  end
  subgraph Server["FastAPI application (app/backend/triage)"]
    AUTH[auth & roles<br/>JWT]
    API[REST routers<br/>users · projects · reports · imports · predict · research]
    PRED[prediction service<br/>TriageModel]
    IMP[importers<br/>CSV · Bugzilla REST · GitHub REST]
    REG[model registry<br/>artifacts/*.joblib]
  end
  DB[(SQLite / PostgreSQL)]
  BZ[(bugzilla.mozilla.org)]
  GH[(api.github.com)]
  UI -- HTTPS / JSON --> API
  API --> AUTH
  API --> PRED --> REG
  API --> IMP
  IMP --> BZ
  IMP --> GH
  API --> DB
  PRED --> DB
```

The model (`TriageModel`) is the study's calibrated ordinal LinearSVC (oUc) with three additions for triagers:
reliability by confidence (measured on validation data), the words that pushed the decision, and similar past reports;
plus the change detector that flags reporter severities likely to be changed.

## 7. Database

```mermaid
erDiagram
  USER ||--o{ REPORT : submits
  USER ||--o{ DECISION : makes
  USER ||--o{ IMPORT_JOB : starts
  USER ||--o{ AUDIT_LOG : causes
  PROJECT ||--o{ REPORT : contains
  PROJECT ||--o{ IMPORT_JOB : receives
  REPORT ||--o{ PREDICTION : gets
  REPORT ||--o{ DECISION : gets
  MODEL_VERSION ||--o{ PREDICTION : produces
  MODEL_VERSION ||--o{ DRIFT_SNAPSHOT : measured_by
  USER { int id PK; string email UK; string name; string password_hash; string role; bool is_active; datetime created_at }
  PROJECT { int id PK; string key UK; string name; string tracker; json source_config; datetime created_at }
  REPORT { int id PK; int project_id FK; string external_id; string title; text description; string component; string reporter_severity; string source; string status; int created_by FK; datetime filed_at; datetime created_at }
  PREDICTION { int id PK; int report_id FK; int model_version_id FK; int level; string confidence; float reliability; bool second_look; json scores; json explanation; datetime created_at }
  DECISION { int id PK; int report_id FK; int triager_id FK; int level; bool agreed_with_model; string comment; datetime created_at }
  MODEL_VERSION { int id PK; string name UK; string file; string dataset; json metrics; bool is_active; datetime created_at }
  DRIFT_SNAPSHOT { int id PK; int model_version_id FK; date period_start; date period_end; int n; float agreement; float macro_f1; float oov; datetime created_at }
  IMPORT_JOB { int id PK; int project_id FK; string kind; json params; string status; int n_imported; int n_skipped; string error; int created_by FK; datetime started_at; datetime finished_at }
  AUDIT_LOG { int id PK; int user_id FK; string action; string entity; int entity_id; json details; datetime at }
```

`(project_id, external_id)` is unique, so importing the same tracker items twice skips the duplicates.

## 8. API (version 1)

All paths start with `/api`. 🔒 = needs a token; role in brackets.

| Method | Path | Who | Purpose |
|---|---|---|---|
| POST | /auth/login | anyone | e-mail + password → access token |
| GET | /auth/me | 🔒 any | the signed-in user |
| GET, POST | /users | 🔒 admin | list / create users |
| PATCH | /users/{id} | 🔒 admin | change role, name, active flag, password |
| GET, POST | /projects | 🔒 any / admin | list / create projects |
| POST | /reports | 🔒 any | submit one report (predicted on arrival) |
| GET | /reports | 🔒 any | list with filters: project, status, predicted level, flagged, text search; reporters see their own |
| GET | /reports/{id} | 🔒 any | report with its predictions and decisions |
| POST | /imports/csv | 🔒 triager | upload a CSV (title, description, component, severity, external_id, created_at) |
| POST | /imports/bugzilla | 🔒 triager | import from a Bugzilla REST server by product, component and date |
| POST | /imports/github | 🔒 triager | import issues from owner/repo (token optional, never stored) |
| GET | /imports | 🔒 triager | import jobs and their counts |
| POST | /predict | 🔒 any | predict without storing (try-out) |
| GET | /model | 🔒 any | active model metadata |
| GET | /research/drift, /research/labels | 🔒 any | study results for the monitor pages |
| GET | /health | anyone | status |

Steps 12–16 add `/triage/queue`, `/reports/{id}/decision`, `/models`, `/models/{id}/activate`, `/models/retrain`,
`/drift`, `/dashboard` and `/audit`.

## 9. Code layout

```
app/backend/triage/        the server package
  config.py db.py models.py schemas.py security.py
  services/predictor.py services/importers.py
  routers/auth.py users.py projects.py reports.py imports.py predict.py research.py
  main.py cli.py
app/backend/triage_model.py the model wrapper (training in app/backend/train.py)
app/frontend/              React app (Vite)
tests/                     unit, API and model tests
```
