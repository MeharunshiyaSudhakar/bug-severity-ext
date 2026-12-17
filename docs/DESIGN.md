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
| N5 | Runs on Windows, macOS and Linux with Python 3.12+ (one-click start), or in Docker; SQLite by default, PostgreSQL through `DATABASE_URL` |
| N6 | Every number shown about model quality comes from a stored evaluation, not typed by hand |

## 5. Use cases

![Use cases](diagrams/use_cases.png)

```mermaid
flowchart LR
  R([Reporter])
  T([Triager])
  A([Admin])
  subgraph GR["Reporter"]
    direction TB
    UC1[Sign in, change password]
    UC2[Submit a report and<br/>see its prediction]
    UC3[See own reports]
  end
  subgraph GT["Triager"]
    direction TB
    UC4[Work the triage queue:<br/>accept or change severity]
    UC5[Import reports:<br/>CSV, Bugzilla, GitHub]
    UC6[Browse and filter all reports]
    UC7[Dashboard]
    UC8[Drift monitor and alerts]
    UC9[Research results]
  end
  subgraph GA["Admin"]
    direction TB
    UC10[Retrain, activate, reject,<br/>roll back model versions]
    UC11[Manage users]
    UC12[Manage projects and<br/>data sources]
    UC13[Change settings]
    UC14[Read the audit log]
  end
  R --- GR
  T --- GT
  A --- GA
  T -. "is also a" .-> R
  A -. "is also a" .-> T
```

## 6. Architecture

![Architecture](diagrams/architecture.png)

```mermaid
flowchart TB
  subgraph L1["Presentation: browser"]
    UI["React single-page app (built with Vite)<br/>Submit · Triage queue · Reports · Import · Dashboard · Models · Drift monitor · Research · Admin · Account"]
  end
  subgraph L2["Application: FastAPI server"]
    direction LR
    MW["Security middleware<br/>security headers, CSP,<br/>sign-in lock-out"]
    AUTH["Authentication and roles<br/>JWT bearer tokens,<br/>PBKDF2 password hashes"]
    RT["REST routers /api/...<br/>auth · users · projects · reports · triage<br/>imports · predict · research · models<br/>drift · dashboard · settings · audit"]
    MW --> AUTH --> RT
  end
  subgraph L3["Services"]
    direction LR
    PRED["Prediction service<br/>TriageModel: oUc ordinal SVM,<br/>confidence, words, similar reports,<br/>second-look detector"]
    IMP["Importers<br/>CSV · Bugzilla REST · GitHub REST"]
    RET["Retraining<br/>background task, hold-out check"]
    DRI["Drift monitor<br/>agreement, Macro-F1, unknown words"]
    SET["Settings store"]
    PRED ~~~ IMP ~~~ RET ~~~ DRI ~~~ SET
  end
  subgraph L4["Data"]
    direction LR
    DB[("Database<br/>SQLite or PostgreSQL")]
    ART[("Model files<br/>artifacts/*.joblib")]
    RES[("Study results<br/>results/*/summary.json")]
    DB ~~~ ART ~~~ RES
  end
  EXT[("Bugzilla server<br/>GitHub API")]
  L1 -- "HTTPS, JSON" --> L2
  L2 --> L3
  L3 --> L4
  L3 -- "imports over HTTPS" --> EXT
```

Requests pass the security middleware (security headers, content security policy, sign-in lock-out), then token and
role checks, then a router. Routers call services; long work (retraining) runs as a background task. The model
(`TriageModel`) is the study's calibrated ordinal LinearSVC (oUc) with three additions for triagers: reliability by
confidence (measured on validation data), the words that pushed the decision, and similar past reports; plus the
change detector that flags reporter severities likely to be changed. Model files are loaded once and cached; a whole
import is predicted in one vectorised batch.

## 7. Database

Generated from the SQLAlchemy tables by `scripts/make_docs.py` (`docs/diagrams/er.mmd`).

![Database](diagrams/er.png)

<!-- ER:start -->
```mermaid
erDiagram
  MODEL_VERSIONS ||--o{ DRIFT_SNAPSHOTS : "model_version_id"
  MODEL_VERSIONS ||--o{ PREDICTIONS : "model_version_id"
  PROJECTS ||--o{ IMPORT_JOBS : "project_id"
  PROJECTS ||--o{ REPORTS : "project_id"
  REPORTS ||--o{ DECISIONS : "report_id"
  REPORTS ||--o{ PREDICTIONS : "report_id"
  USERS ||--o{ AUDIT_LOG : "user_id"
  USERS ||--o{ DECISIONS : "triager_id"
  USERS ||--o{ IMPORT_JOBS : "created_by"
  USERS ||--o{ MODEL_VERSIONS : "created_by"
  USERS ||--o{ REPORTS : "created_by"
  PROJECTS {
    integer id PK
    string key UK
    string name
    string tracker
    json source_config
    datetime created_at
  }
  SETTINGS {
    string key PK
    json value
    datetime updated_at
  }
  USERS {
    integer id PK
    string email UK
    string name
    string password_hash
    string role
    boolean is_active
    datetime created_at
  }
  AUDIT_LOG {
    integer id PK
    integer user_id FK
    string action
    string entity
    integer entity_id
    json details
    datetime at
  }
  IMPORT_JOBS {
    integer id PK
    integer project_id FK
    string kind
    json params
    string status
    integer n_imported
    integer n_skipped
    text error
    integer created_by FK
    datetime started_at
    datetime finished_at
  }
  MODEL_VERSIONS {
    integer id PK
    string name UK
    string file
    string dataset
    json metrics
    boolean is_active
    datetime created_at
    string status
    json holdout_check
    text notes
    datetime activated_at
    integer created_by FK
  }
  REPORTS {
    integer id PK
    integer project_id FK
    string external_id
    string title
    text description
    string component
    string reporter_severity
    string source
    string status
    integer created_by FK
    datetime filed_at
    datetime created_at
  }
  DECISIONS {
    integer id PK
    integer report_id FK
    integer triager_id FK
    integer level
    boolean agreed_with_model
    string comment
    datetime created_at
  }
  DRIFT_SNAPSHOTS {
    integer id PK
    integer model_version_id FK
    date period_start
    date period_end
    integer n
    float agreement
    float macro_f1
    float oov
    datetime created_at
  }
  PREDICTIONS {
    integer id PK
    integer report_id FK
    integer model_version_id FK
    integer level
    string confidence
    float reliability
    boolean second_look
    json scores
    json explanation
    datetime created_at
  }
```
<!-- ER:end -->

`(project_id, external_id)` is unique in `reports`, so importing the same tracker items twice skips the duplicates.
Every report keeps all its predictions (one per model version that predicted it) and all its decisions; the latest of
each is the current one. `model_versions.holdout_check` stores the retraining check; `settings` holds the values an
admin can change; `audit_log` records every sign-in, import, decision, model, user, project and setting change.

## 8. API (version 1)

39 endpoints under `/api`, all JSON, bearer-token authentication. The full reference, with who may call each endpoint,
its parameters and body fields, and a tested example session, is generated from the code: **`docs/API.md`**
(machine-readable: `docs/api/openapi.json`; interactive: `/docs` on the running server, served without internet).

| Area | Endpoints |
|---|---|
| Sign-in and account | `POST /auth/login`, `GET /auth/me`, `POST /auth/password` |
| Users, projects (admin) | `/users`, `/users/{id}`, `/projects`, `/projects/{id}` |
| Reports and triage | `/reports`, `/reports/{id}`, `/reports/{id}/predict`, `/triage/queue`, `/reports/{id}/decision`, `/reports/{id}/reopen` |
| Imports | `/imports/csv`, `/imports/bugzilla`, `/imports/github`, `/imports` |
| Prediction and research | `/predict`, `/model`, `/research/drift`, `/research/labels` |
| Model management | `/models`, `/models/{id}`, `/models/retrain`, `/models/{id}/activate`, `/models/{id}/reject`, `/models/rollback` |
| Monitoring | `/drift`, `/drift/snapshot`, `/drift/snapshots`, `/dashboard` |
| Settings and audit (admin) | `/settings`, `/settings/{key}`, `/audit` |

## 9. Report lifecycle

![Report lifecycle](diagrams/report_lifecycle.png)

```mermaid
sequenceDiagram
  autonumber
  actor Rep as Reporter
  participant UI as Web app
  participant API as API server
  participant M as Prediction service
  participant DB as Database
  actor Tri as Triager
  actor Adm as Admin
  Rep->>UI: fill in title, description, component, own severity
  UI->>API: POST /api/reports
  API->>DB: store report
  API->>M: predict with the active model
  M-->>API: level, confidence, words, similar reports, second-look flag
  API->>DB: store prediction with the model version
  API-->>UI: report and prediction
  Tri->>UI: open the triage queue
  UI->>API: GET /api/triage/queue
  API->>DB: untriaged reports, high first, then flagged, then oldest
  API-->>UI: queue
  Tri->>UI: accept or change the severity
  UI->>API: POST /api/reports/{id}/decision
  API->>DB: store decision (agreed with model or not), audit log
  Note over API,DB: decisions are the feedback for monitoring and retraining
  Adm->>UI: drift monitor shows an alert, admin starts retraining
  UI->>API: POST /api/models/retrain
  API->>M: background: train challenger, check on newest quarter, refit
  M->>DB: new candidate version with its hold-out check
  Adm->>UI: activate the candidate (or reject, or roll back later)
  UI->>API: POST /api/models/{id}/activate
  API->>M: switch model, predict untriaged reports again
```

## 10. Model lifecycle and retraining

![Model lifecycle](diagrams/model_lifecycle.png) ![Retraining](diagrams/retraining.png)

```mermaid
stateDiagram-v2
  [*] --> training: admin starts retraining
  training --> failed: error while training
  training --> candidate: trained and checked on the newest quarter
  candidate --> active: admin activates (passed the check,<br/>or "activate anyway")
  candidate --> rejected: admin rejects
  active --> retired: another version is activated
  retired --> active: roll back / activate again
  failed --> [*]
  rejected --> [*]
```

```mermaid
flowchart TB
  A["Triaged reports<br/>(label = latest triager decision)"] --> C
  B["Base data: historic reports<br/>(if the setting allows)"] --> C
  C["Clean, drop duplicate texts<br/>(before any split)"] --> D["Hold-out = triaged reports of the newest<br/>retrain_holdout_days (default 91 days)"]
  D --> E["Challenger: train on everything before the hold-out<br/>temporal validation slice for C and thresholds<br/>leakage assertions"]
  D --> F["Active model (champion)"]
  E --> G{"challenger ≥<br/>champion − margin<br/>on the hold-out?"}
  F --> G
  G -- yes --> H["check passed"]
  G -- no --> I["check not passed"]
  H --> J["Refit on all data with the challenger's C<br/>save as a new candidate version"]
  I --> J
  J --> K["Admin decides on the Models page:<br/>activate · activate anyway · reject"]
```

A candidate is never activated automatically. The hold-out check uses only triaged reports newer than everything the
challenger trained on, with the same leak-free rules as the study (deduplication before the split, time-ordered
validation slice, leakage assertions).

## 11. Deployment

![Deployment](diagrams/deployment.png)

```mermaid
flowchart LR
  subgraph L["Laptop: one-click start (run_windows.bat / start.sh)"]
    V[".venv: Python 3.12+, pinned packages"] --> U1["uvicorn: API + built web app<br/>127.0.0.1:8000"]
    U1 --> S1[("triage.db (SQLite)<br/>.secret_key")]
  end
  subgraph D["Server: Docker Compose"]
    C1["container 'app'<br/>API + web app :8000<br/>non-root user, health check"] --> VOL[("volume triage-data<br/>SQLite, signing key, retrained models")]
    C2["container 'app-pg' (profile postgres)<br/>:8001"] --> PG[("container 'db'<br/>PostgreSQL 16")]
  end
  B1[Browser] --> U1
  B2[Browsers] --> C1
  B2 --> C2
  C1 -. "imports over HTTPS" .-> EXT[(Bugzilla, GitHub)]
```

## 12. Code layout

```
app/backend/triage/            the server package
  config.py db.py models.py schemas.py security.py main.py cli.py
  routers/   auth users projects reports triage imports predict models_admin drift dashboard admin
  services/  predictor importers retrain drift replay settings_store
  static/swagger-ui/           API docs page assets (offline)
app/backend/triage_model.py    the model wrapper (training: app/backend/train.py)
app/backend/artifacts/         shipped model files (msr2013, bugsrepo) and their metadata
app/backend/demo/              MSR 2013 base data and the replay file for the demo
app/frontend/src/              React app (Vite); built app in app/frontend/dist
ordtriage/ ext/ scripts/       research code: data protocol, metrics, history, labels, drift, LLM, LoRA, docs, screenshots
results/                       every number the system and the papers report (summary.json files)
tests/                         unit, API, model, packaging and end-to-end (headless Chrome) tests
docs/                          design, user manual, API reference, quality report, diagrams, screenshots
Dockerfile docker-compose.yml run_windows.bat start.sh
```
