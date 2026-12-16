"""API tests for the triage system: login and roles, projects, report intake (form, CSV, Bugzilla, GitHub)."""
import json, sys
from pathlib import Path
import joblib
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app" / "backend")); sys.path.insert(0, str(ROOT / "tests"))
pytest.importorskip("fastapi"); pytest.importorskip("sqlalchemy"); pytest.importorskip("jwt")
from fastapi.testclient import TestClient
from test_app import _frame
from triage_model import TriageModel


@pytest.fixture(scope="module")
def client(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("triage")
    tr, va = _frame(600, 1), _frame(200, 2)
    ftr, fva = tr["severity"].to_numpy().copy(), va["severity"].to_numpy().copy()
    ftr[:60] = 1; fva[:20] = 1                                     # some reporter severities differ from the final one
    m = TriageModel(Cs=(0.1,), n_similar_pool=100).fit(tr, va, ftr, fva)
    joblib.dump(m, tmp / "tiny.joblib"); (tmp / "tiny.json").write_text(json.dumps({"data": "synthetic", "test": {}}))
    from triage import config, db
    config.settings.artifacts, config.settings.model_name = tmp, "tiny"
    config.settings.secret_key = "test-secret-" + "x" * 32
    db.configure(f"sqlite:///{tmp / 't.db'}")
    from triage.main import create_app
    from triage.models import User
    from triage.security import hash_password
    db.init_db()
    with db.SessionLocal() as s:
        s.add(User(email="admin@x.org", name="Admin", role="admin", password_hash=hash_password("admin123")))
        s.commit()
    with TestClient(create_app(serve_frontend=False)) as c:
        yield c


def login(c, email, pw):
    r = c.post("/api/auth/login", json={"email": email, "password": pw})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture(scope="module")
def setup(client):
    A = login(client, "admin@x.org", "admin123")
    for email, role in (("tri@x.org", "triager"), ("rep@x.org", "reporter"), ("rep2@x.org", "reporter")):
        r = client.post("/api/users", headers=A, json={"email": email, "name": role, "password": "pass1234", "role": role})
        assert r.status_code == 201, r.text
    p = client.post("/api/projects", headers=A, json={"key": "FX", "name": "Firefox", "tracker": "bugzilla"}).json()
    return {"A": A, "T": login(client, "tri@x.org", "pass1234"), "R": login(client, "rep@x.org", "pass1234"),
            "R2": login(client, "rep2@x.org", "pass1234"), "pid": p["id"]}


def test_login_and_roles(client, setup):
    assert client.get("/api/auth/me").status_code == 401
    assert client.post("/api/auth/login", json={"email": "admin@x.org", "password": "wrong"}).status_code == 401
    assert client.get("/api/auth/me", headers=setup["T"]).json()["role"] == "triager"
    assert client.get("/api/users", headers=setup["R"]).status_code == 403
    assert client.post("/api/projects", headers=setup["T"], json={"key": "NO", "name": "x"}).status_code == 403
    assert client.post("/api/users", headers=setup["A"], json={"email": "w@x.org", "name": "w", "password": "short"}).status_code == 400
    assert client.post("/api/users", headers=setup["A"], json={"email": "tri@x.org", "name": "d", "password": "pass1234"}).status_code == 409
    me = client.get("/api/auth/me", headers=setup["A"]).json()
    assert client.patch(f"/api/users/{me['id']}", headers=setup["A"], json={"role": "reporter"}).status_code == 400


def test_deactivated_user_cannot_sign_in(client, setup):
    r = client.post("/api/users", headers=setup["A"], json={"email": "gone@x.org", "name": "g", "password": "pass1234"})
    uid = r.json()["id"]
    tok = login(client, "gone@x.org", "pass1234")
    client.patch(f"/api/users/{uid}", headers=setup["A"], json={"is_active": False})
    assert client.get("/api/auth/me", headers=tok).status_code == 401
    assert client.post("/api/auth/login", json={"email": "gone@x.org", "password": "pass1234"}).status_code == 403


def test_submit_report_is_predicted(client, setup):
    r = client.post("/api/reports", headers=setup["R"], json={"project_id": setup["pid"], "title": "crash hang with dataloss",
                                                             "reporter_severity": "Minor"})
    assert r.status_code == 201, r.text
    d = r.json()
    assert d["prediction"]["severity"] == "high" and d["source"] == "form" and d["reporter_severity"] == "minor"
    assert d["prediction"]["explanation"]["review"]["model_agrees"] is False
    assert client.get(f"/api/reports/{d['id']}", headers=setup["R2"]).status_code == 404       # not theirs
    assert client.get(f"/api/reports/{d['id']}", headers=setup["T"]).status_code == 200
    mine = client.get("/api/reports", headers=setup["R"]).json()
    assert mine["total"] >= 1 and all(i["created_by"] == d["created_by"] for i in mine["items"])
    assert client.get("/api/reports", headers=setup["R2"]).json()["total"] == 0


def test_csv_import_skips_duplicates(client, setup):
    csv = "id,title,description,severity,component\n1,typo cosmetic label,,trivial,ui\n2,crash hang dataloss,boom,,core\n2,crash again dup,,,\n3,ab,,,\n"
    r = client.post("/api/imports/csv", headers=setup["T"], data={"project_id": setup["pid"]},
                    files={"file": ("r.csv", csv.encode(), "text/csv")})
    j = r.json(); assert r.status_code == 201 and j["status"] == "done", r.text
    assert (j["n_imported"], j["n_skipped"]) == (2, 1)
    r = client.post("/api/imports/csv", headers=setup["T"], data={"project_id": setup["pid"]},
                    files={"file": ("r.csv", csv.encode(), "text/csv")})
    assert (r.json()["n_imported"], r.json()["n_skipped"]) == (0, 3)
    bad = client.post("/api/imports/csv", headers=setup["T"], data={"project_id": setup["pid"]},
                      files={"file": ("b.csv", b"foo,bar\n1,2\n", "text/csv")}).json()
    assert bad["status"] == "failed" and "title" in bad["error"]
    assert client.post("/api/imports/csv", headers=setup["R"], data={"project_id": setup["pid"]},
                       files={"file": ("r.csv", csv.encode(), "text/csv")}).status_code == 403
    flagged = client.get("/api/reports", headers=setup["T"], params={"level": 2, "q": "crash"}).json()
    assert flagged["total"] >= 1


def test_bugzilla_import(client, setup):
    from triage.routers import imports
    calls = []

    def fake(url, headers=None):
        calls.append(url)
        if "/rest/bug?" in url:
            return 200, {"bugs": [{"id": 101, "summary": "Browser crash hang on startup", "component": "General",
                                   "severity": "--", "creation_time": "2024-03-01T10:00:00Z", "type": "defect"},
                                  {"id": 102, "summary": "typo cosmetic in menu label", "component": "UI",
                                   "severity": "S4", "creation_time": "2024-03-02T10:00:00Z", "type": "defect"}]}
        return 200, {"bugs": {"101": {"comments": [{"count": 0, "text": "dataloss after crash"}]},
                              "102": {"comments": [{"count": 0, "text": "label typo"}]}}}
    imports.FETCH["fn"] = fake
    try:
        r = client.post("/api/imports/bugzilla", headers=setup["T"],
                        json={"project_id": setup["pid"], "product": "Firefox", "since": "2024-03-01", "limit": 10})
    finally:
        from triage.services import importers
        imports.FETCH["fn"] = importers.http_fetch
    j = r.json(); assert j["status"] == "done" and j["n_imported"] == 2, r.text
    assert "product=Firefox" in calls[0] and "type=defect" in calls[0]
    items = client.get("/api/reports", headers=setup["T"], params={"q": "101"}).json()["items"]
    assert items[0]["reporter_severity"] == "" and items[0]["description"] == "dataloss after crash"
    assert items[0]["prediction"]["severity"] == "high"


def test_github_import_never_stores_token(client, setup):
    from triage.routers import imports
    pages = {"1": [{"number": 7, "title": "crash hang dataloss on save", "body": "trace", "created_at": "2024-01-01T00:00:00Z",
                    "labels": [{"name": "severity: critical"}, {"name": "component: editor"}]},
                   {"number": 8, "title": "a pull request", "pull_request": {}, "labels": []},
                   {"number": 9, "title": "wrong layout option in menu", "body": None, "created_at": "2024-01-02T00:00:00Z", "labels": []}],
             "2": []}
    seen = {}

    def fake(url, headers=None):
        seen["auth"] = (headers or {}).get("Authorization")
        from urllib.parse import parse_qs, urlsplit
        return 200, pages[parse_qs(urlsplit(url).query)["page"][0]]
    imports.FETCH["fn"] = fake
    try:
        r = client.post("/api/imports/github", headers=setup["T"],
                        json={"project_id": setup["pid"], "repo": "octo/app", "token": "secret-token", "limit": 50})
    finally:
        from triage.services import importers
        imports.FETCH["fn"] = importers.http_fetch
    j = r.json(); assert j["status"] == "done" and j["n_imported"] == 2, r.text
    assert seen["auth"] == "Bearer secret-token"
    assert "secret-token" not in json.dumps(j) and j["params"]["used_token"] is True
    jobs = client.get("/api/imports", headers=setup["T"]).json()
    assert all("secret-token" not in json.dumps(x) for x in jobs)
    it = client.get("/api/reports", headers=setup["T"], params={"q": "7"}).json()["items"][0]
    assert it["reporter_severity"] == "critical" and it["component"] == "editor" and it["source"] == "github"


def test_predict_and_model_endpoints(client, setup):
    r = client.post("/api/predict", headers=setup["R"], json={"title": "typo cosmetic label"}).json()
    assert r["severity"] == "low" and r["model_version"] == "tiny"
    assert client.get("/api/model", headers=setup["R"]).json()["name"] == "tiny"
    assert client.post("/api/predict", json={"title": "typo"}).status_code == 401


def test_repredict_adds_a_prediction(client, setup):
    rid = client.get("/api/reports", headers=setup["T"]).json()["items"][0]["id"]
    n0 = len(client.get(f"/api/reports/{rid}", headers=setup["T"]).json()["predictions"])
    r = client.post(f"/api/reports/{rid}/predict", headers=setup["T"])
    assert r.status_code == 200 and len(r.json()["predictions"]) == n0 + 1
    assert r.json()["predictions"][-1]["model_version_id"] is not None
    assert client.post(f"/api/reports/{rid}/predict", headers=setup["R"]).status_code == 403


def test_batch_prediction_matches_single():
    sys.path.insert(0, str(ROOT / "app" / "backend"))
    from test_app import _frame
    tr, va = _frame(600, 5), _frame(200, 6)
    m = TriageModel(Cs=(0.1,), n_similar_pool=100).fit(tr, va)
    items = [("crash hang dataloss", "", "ui", "minor"), ("typo cosmetic label", "boom", None, None), ("wrong layout", "", "", "S1")]
    batch = m.predict_many(items)
    assert batch == [m.predict(*it) for it in items]


def test_triage_queue_and_decisions(client, setup):
    q = client.get("/api/triage/queue", headers=setup["T"]).json()
    assert q["total"] >= 3
    levels = [i["prediction"]["level"] for i in q["items"]]
    assert levels == sorted(levels, reverse=True)                       # most severe first
    top = q["items"][0]
    r = client.post(f"/api/reports/{top['id']}/decision", headers=setup["T"],
                    json={"level": top["prediction"]["level"], "comment": "confirmed"})
    d = r.json(); assert r.status_code == 200 and d["status"] == "triaged" and d["decision"]["agreed_with_model"] is True
    other = q["items"][1]
    new_level = (other["prediction"]["level"] + 1) % 3
    d2 = client.post(f"/api/reports/{other['id']}/decision", headers=setup["T"], json={"severity": ["low", "medium", "high"][new_level]}).json()
    assert d2["decision"]["agreed_with_model"] is False and d2["decision"]["level"] == new_level
    q2 = client.get("/api/triage/queue", headers=setup["T"]).json()
    assert q2["total"] == q["total"] - 2 and top["id"] not in [i["id"] for i in q2["items"]]
    assert client.post(f"/api/reports/{top['id']}/decision", headers=setup["R"], json={"level": 1}).status_code == 403
    assert client.post(f"/api/reports/{top['id']}/decision", headers=setup["T"], json={}).status_code == 422
    assert client.post(f"/api/reports/{top['id']}/reopen", headers=setup["T"]).json()["status"] == "new"
    client.post(f"/api/reports/{top['id']}/decision", headers=setup["T"], json={"level": top["prediction"]["level"]})
    assert client.get("/api/reports", headers=setup["T"], params={"status": "triaged"}).json()["total"] >= 2


def _history_csv(path, n, seed, start, freq):
    import numpy as np, pandas as pd
    rng = np.random.default_rng(seed)
    cue = {0: "typo cosmetic label", 1: "wrong layout option", 2: "crash hang dataloss"}
    raw = {0: "minor", 1: "normal", 2: "major"}
    y = rng.integers(0, 3, n)
    t = pd.date_range(start, periods=n, freq=freq, tz="UTC")
    pd.DataFrame({"report_id": [f"h{seed}-{i}" for i in range(n)],
                  "title": [f"{cue[k]} {' '.join(rng.choice(['page', 'button', 'menu', 'tab', 'dialog'], 3))} id{seed}x{i}" for i, k in enumerate(y)],
                  "description": "", "product": "P", "component": "ui",
                  "sev_first": [raw[k] if i % 7 else "normal" for i, k in enumerate(y)], "sev_final": [raw[k] for k in y],
                  "sev_final_when": (t.astype("int64") // 10**9 + 3600), "created_at": t.astype(str)}).to_csv(path, index=False)
    return path


def test_replay_retrain_check_activate_rollback(client, setup, tmp_path):
    from triage import config, db
    from triage.services import replay
    import pandas as pd
    start = (pd.Timestamp.now(tz="UTC") - pd.Timedelta(days=205)).floor("D")       # history up to about now
    config.settings.base_data = _history_csv(tmp_path / "base.csv", 800, 11, str(start - pd.Timedelta(days=200)), "6h")
    with db.SessionLocal() as s:
        out = replay.replay(s, _history_csv(tmp_path / "replay.csv", 600, 12, str(start), "8h"), "HIST", leave_open=10)
    assert out["imported"] == 600 and out["triaged"] == 590 and out["agreement"] > 0.5
    A = setup["A"]
    assert client.post("/api/models/retrain", headers=setup["T"]).status_code == 403
    r = client.post("/api/models/retrain", headers=A)
    assert r.status_code == 202, r.text
    vid = r.json()["id"]
    v = client.get(f"/api/models/{vid}", headers=A).json()            # the background job has run in the test client
    assert v["status"] == "candidate", v["notes"] + str(v.get("metrics", {}).get("traceback"))
    hc = v["holdout_check"]
    assert hc["n_holdout"] >= 50 and "challenger" in hc and "champion" in hc and hc["passed"] in (True, False)
    assert hc["holdout_start"] > str(start.date())
    vs = client.get("/api/models", headers=setup["T"]).json()
    old = next(x for x in vs if x["is_active"])
    force = not hc["passed"]
    r = client.post(f"/api/models/{vid}/activate", headers=A, json={"force": force})
    assert r.status_code == 200, r.text
    assert client.get("/api/model", headers=A).json()["name"] == v["name"]
    assert client.post(f"/api/models/{vid}/activate", headers=A, json={}).status_code == 409     # already active
    r = client.post("/api/models/rollback", headers=A)
    assert r.status_code == 200 and r.json()["active"]["id"] == old["id"]
    assert client.get("/api/model", headers=A).json()["name"] == old["name"]
    assert client.post(f"/api/models/{vid}/reject", headers=A).json()["status"] == "rejected"
    acts = [a["action"] for a in client.get("/api/audit", headers=A, params={"size": 50}).json()["items"]] \
        if client.get("/api/audit", headers=A).status_code == 200 else []
    assert not acts or {"model_trained", "model_rolled_back"} <= set(acts)


def test_drift_monitor(client, setup):
    assert client.get("/api/drift", headers=setup["R"]).status_code == 403
    d = client.get("/api/drift", headers=setup["T"]).json()
    ok = [p for p in d["periods"] if p["enough"]]
    assert ok and d["pooled"]["n"] >= 500
    p = ok[-1]
    assert 0 <= p["agreement"] <= 1 and len(p["macro_f1_ci95"]) == 2 and abs(sum(p["decided_mix"]) - 1) < 1e-3
    assert p["oov"] is not None and isinstance(p["flags"], list)
    assert d["baselines"] and isinstance(d["alerts"], list)
    r = client.post("/api/drift/snapshot", headers=setup["T"]).json()
    assert r["saved"] == len(ok)
    assert len(client.get("/api/drift/snapshots", headers=setup["T"]).json()) == len(ok)
    client.post("/api/drift/snapshot", headers=setup["T"])                 # saving again updates, not duplicates
    assert len(client.get("/api/drift/snapshots", headers=setup["T"]).json()) == len(ok)


def test_dashboard(client, setup):
    assert client.get("/api/dashboard", headers=setup["R"]).status_code == 403
    d = client.get("/api/dashboard", headers=setup["T"]).json()
    t = d["totals"]
    assert t["reports"] == t["open"] + t["triaged"]
    cm = d["confusion"]["rows_predicted_cols_decided"]
    assert sum(map(sum, cm)) == sum(d["decided_mix"]) and 0 <= d["agreement"] <= 1
    assert abs(d["agreement"] - sum(cm[i][i] for i in range(3)) / sum(map(sum, cm))) < 1e-3
    assert sum(sum(v) for v in d["volume"]["series"].values()) == t["reports"]
    assert d["time_to_triage_hours"]["excluded_replay"] >= 590           # replayed decisions have no real triage time
    assert d["components"] and d["triagers"]


def test_admin_settings_audit_projects_password(client, setup):
    A, T = setup["A"], setup["T"]
    assert client.get("/api/settings", headers=T).status_code == 403
    s = {x["key"]: x for x in client.get("/api/settings", headers=A).json()}
    assert s["drift_alert_drop"]["value"] == 0.05
    assert client.put("/api/settings/drift_alert_drop", headers=A, json={"value": 0.08}).json()["value"] == 0.08
    assert client.put("/api/settings/drift_period", headers=A, json={"value": "week"}).status_code == 422
    assert client.put("/api/settings/nope", headers=A, json={"value": 1}).status_code == 404
    assert client.get("/api/drift", headers=T).json()["alert_drop"] == 0.08            # the monitor uses it
    client.put("/api/settings/drift_alert_drop", headers=A, json={"value": 0.05})
    pid = setup["pid"]
    r = client.patch(f"/api/projects/{pid}", headers=A, json={"source_config": {"product": "Core", "server": "http://evil"}})
    assert r.status_code == 422                                                         # https only
    r = client.patch(f"/api/projects/{pid}", headers=A, json={"name": "Firefox desktop", "source_config": {"product": "Core"}})
    assert r.status_code == 200 and r.json()["source_config"] == {"product": "Core"}
    assert client.patch(f"/api/projects/{pid}", headers=T, json={"name": "x"}).status_code == 403
    # own password
    assert client.post("/api/auth/password", headers=T, json={"current": "wrong", "new": "newpass99"}).status_code == 400
    assert client.post("/api/auth/password", headers=T, json={"current": "pass1234", "new": "newpass99"}).status_code == 204
    assert client.post("/api/auth/login", json={"email": "tri@x.org", "password": "newpass99"}).status_code == 200
    client.post("/api/auth/password", headers=T, json={"current": "newpass99", "new": "pass1234"})
    # audit log with filters
    a = client.get("/api/audit", headers=A, params={"action": "setting_changed"}).json()
    assert a["total"] >= 2 and all(x["action"] == "setting_changed" for x in a["items"])
    assert {"login", "project_updated", "password_changed", "decision"} <= set(a["actions"])
    assert client.get("/api/audit", headers=T).status_code == 403


def test_research_endpoints_serve_results_files(client, setup):
    T = setup["T"]
    for ds in ("msr2013", "bugsrepo"):
        d = client.get("/api/research/drift", headers=T, params={"dataset": ds}).json()
        assert set(d["pooled"]) >= {"static", "expanding"} and "expanding vs static" in d["paired"]
        lab = client.get("/api/research/labels", headers=T, params={"dataset": ds}).json()
        assert 0.9 < lab["filing_vs_final"]["level_agreement"] < 1 and "text_oUc" in lab["test_metrics"]
    assert client.get("/api/research/drift", headers=T, params={"dataset": "nope"}).status_code == 404
    r = client.post("/api/predict", headers=setup["R"], json={"title": "crash hang dataloss on save"}).json()
    assert r["severity"] == "high" and r["model_version"]


def test_login_rate_limit_and_security_headers(client, setup):
    from triage.security import email_limiter, ip_limiter
    try:
        codes = [client.post("/api/auth/login", json={"email": "victim@x.org", "password": f"guess{i}x"}).status_code for i in range(7)]
        assert codes[:5] == [401] * 5 and codes[5:] == [429, 429]
        r = client.post("/api/auth/login", json={"email": "victim@x.org", "password": "anything1"})
        assert r.status_code == 429 and int(r.headers["Retry-After"]) > 0
        assert client.post("/api/auth/login", json={"email": "admin@x.org", "password": "admin123"}).status_code == 200  # others unaffected
    finally:
        email_limiter.fails.clear(); ip_limiter.fails.clear()
    h = client.get("/api/health").headers
    assert h["X-Content-Type-Options"] == "nosniff" and h["X-Frame-Options"] == "DENY" and "default-src 'self'" in h["Content-Security-Policy"]
    assert h["Cache-Control"] == "no-store"
    assert "Content-Security-Policy" not in client.get("/docs").headers                 # the docs page needs its CDN scripts
