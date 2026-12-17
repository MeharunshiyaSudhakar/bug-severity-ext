"""Packaging checks (step 19): start scripts, container start-up command, and a model file that loads anywhere."""
import os, re, subprocess, sys
from pathlib import Path
import joblib, pandas as pd

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "app" / "backend"
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(BACKEND))


def test_shipped_model_has_no_arrow_backed_columns():
    """The model must load where pyarrow is not installed (the Docker image and the Windows start do not install it)."""
    m = joblib.load(BACKEND / "artifacts" / "msr2013.joblib")
    for c in m.pool.columns:
        assert not isinstance(m.pool[c].dtype, pd.ArrowDtype) and "pyarrow" not in str(m.pool[c].dtype), c
    assert m.pool.columns.dtype == object


def test_start_scripts_agree_on_python_version():
    sh, bat = (ROOT / "start.sh").read_text(), (ROOT / "run_windows.bat").read_text()
    v_sh = re.search(r"version_info >= \((\d+), (\d+)\)", sh).groups()
    v_bat = re.search(r"version_info >= \((\d+), (\d+)\)", bat).groups()
    assert v_sh == v_bat == ("3", "12")
    for s in (sh, bat):
        assert "installed.ok" in s and "requirements.txt" in s and "replay" in s


def test_create_admin_reads_password_from_environment(tmp_path):
    env = {**os.environ, "TRIAGE_DATA_DIR": str(tmp_path), "TRIAGE_ADMIN_PW": "Secret2026pass"}
    env.pop("DATABASE_URL", None)
    r = subprocess.run([sys.executable, "-m", "triage.cli", "create-admin", "--email", "Boss@Example.test", "--name", "Boss",
                        "--password-env", "TRIAGE_ADMIN_PW"], cwd=BACKEND, env=env, capture_output=True, text=True, timeout=120)
    assert r.returncode == 0, r.stderr
    assert "boss@example.test" in r.stdout and (tmp_path / "triage.db").exists()
    assert "Secret2026pass" not in r.stdout + r.stderr


def test_entrypoint_passes_no_password_on_the_command_line():
    s = (ROOT / "docker" / "entrypoint.sh").read_text()
    assert "--password-env TRIAGE_ADMIN_PASSWORD" in s and '--password "$' not in s


def test_bugsrepo_model_regression():
    """The BugsRepo production model (Kaggle nb09, re-saved with scikit-learn 1.9.1): fixed outputs on four probe reports."""
    import json, pytest
    path = BACKEND / "artifacts" / "bugsrepo.joblib"
    if not path.exists():
        pytest.skip("bugsrepo model not present")
    m = joblib.load(path)
    d = json.loads((ROOT / "tests" / "data_bugsrepo_probe.json").read_text())
    got = [{"level": r["level"], "scores": r["scores"], "flag": (r["review"] or {}).get("flag")}
           for r in m.predict_many([tuple(x) for x in d["probe"]])]
    assert got == d["expected"]
    meta = json.loads((BACKEND / "artifacts" / "bugsrepo.json").read_text())
    assert meta["test"]["macro_f1"] == 0.6272 and "1.9.1" in meta["provenance"]


def test_api_docs_page_works_offline(tmp_path, monkeypatch):
    """/docs must not depend on a CDN: the college demo may run without internet."""
    monkeypatch.setenv("TRIAGE_DATA_DIR", str(tmp_path))
    from fastapi.testclient import TestClient
    from triage.main import create_app
    with TestClient(create_app(serve_frontend=False)) as c:
        html = c.get("/docs").text
        assert "/api-docs-assets/swagger-ui-bundle.js" in html and "cdn." not in html
        assert c.get("/api-docs-assets/swagger-ui-bundle.js").status_code == 200
        assert c.get("/api-docs-assets/swagger-ui.css").status_code == 200
        assert c.get("/openapi.json").json()["info"]["title"] == "Severity Triage System"


def test_training_data_end_per_model_kind():
    """Drift advice must compare decisions with the end of the data a model actually learned from."""
    from triage.services.drift import training_data_end
    assert training_data_end({"period": ["2005-12-31", "2013-01-01"], "test_period_start": "2011-02-16"}) == "2011-02-16"
    assert training_data_end({"period": ["2005-12-31", "2012-12-31"], "train_end": "2012-12-31"}) == "2013-01-01"
    assert training_data_end({"period": ["2005-12-31", "2012-12-31"]}) == "2013-01-01"
    assert training_data_end(None) is None


def test_dashboard_volume_marks_long_gaps(tmp_path, monkeypatch):
    """Months without reports count as zero; a long empty stretch is one marked break, not silently dropped."""
    monkeypatch.setenv("TRIAGE_DATA_DIR", str(tmp_path))
    from fastapi.testclient import TestClient
    from triage.main import create_app
    from triage import cli, db as dbmod
    previous = dbmod.engine.url.render_as_string(hide_password=False)
    dbmod.configure(f"sqlite:///{tmp_path / 'gaps.db'}")             # a database of its own
    try:
        cli.main(["demo-data"])
        _check_gaps(TestClient, create_app)
    finally:
        dbmod.configure(previous)


def _check_gaps(TestClient, create_app):
    with TestClient(create_app(serve_frontend=False)) as c:
        h = {"Authorization": "Bearer " + c.post("/api/auth/login", json={"email": "triager@demo.local", "password": "demo1234"}).json()["access_token"]}
        pid = c.get("/api/projects", headers=h).json()[0]["id"]
        csv = ("external_id,title,component,severity,created_at\n"
               "a1,Crash on start in the editor,Editor,normal,2020-01-05\n"
               "a2,Crash on save in the editor,Editor,normal,2020-03-05\n"
               "a3,Typo in the about dialog box,UI,minor,2021-06-05\n")
        assert c.post("/api/imports/csv", headers=h, data={"project_id": str(pid)}, files={"file": ("r.csv", csv)}).json()["n_imported"] == 3
        v = c.get("/api/dashboard", headers=h).json()["volume"]
        assert v["unit"] == "month" and v["labels"][:3] == ["2020-01-01", "2020-02-01", "2020-03-01"]
        assert sum(v["series"]["csv"]) == 3 and v["series"]["csv"][1] == 0
        assert v["gaps"] == [{"index": 3, "from": "2020-04-01", "to": "2021-05-01", "periods": 14}] and v["labels"][-1] == "2021-06-01"


def test_generated_docs_are_current():
    """docs/API.md, openapi.json, the ER diagram and its copy in DESIGN.md match the code (run scripts/make_docs.py)."""
    sys.path.insert(0, str(ROOT / "scripts"))
    import make_docs
    assert make_docs.check() == []


def test_web_app_files_have_the_right_type_even_if_the_registry_is_wrong(monkeypatch):
    """On many Windows PCs the registry maps .js to text/plain; the browser then refuses the app script (blank page)."""
    import importlib, mimetypes
    from fastapi.testclient import TestClient
    mimetypes.add_type("text/plain", ".js"); mimetypes.add_type("text/plain", ".css")      # what such a registry does
    import triage.main as tm
    tm = importlib.reload(tm)                                                               # the fix runs at import
    dist = ROOT / "app" / "frontend" / "dist"
    js = next((dist / "assets").glob("*.js")).name; css = next((dist / "assets").glob("*.css")).name
    with TestClient(tm.create_app(serve_frontend=True)) as c:
        assert "javascript" in c.get(f"/assets/{js}").headers["content-type"]
        assert c.get(f"/assets/{css}").headers["content-type"].startswith("text/css")
        assert c.get("/favicon.svg").headers["content-type"].startswith("image/svg+xml")
