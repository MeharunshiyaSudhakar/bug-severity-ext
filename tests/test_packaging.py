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
