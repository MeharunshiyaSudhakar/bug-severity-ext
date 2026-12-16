"""Unit tests: passwords and tokens, settings, drift periods, importers' field mapping."""
import sys, time
from datetime import date, datetime, timezone
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app" / "backend"))
pytest.importorskip("jwt"); pytest.importorskip("sqlalchemy")


def test_password_hash_and_rules():
    from fastapi import HTTPException
    from triage.security import check_password_rules, hash_password, verify_password
    h = hash_password("abc12345")
    assert h != hash_password("abc12345")                     # salted
    assert verify_password("abc12345", h) and not verify_password("abc12346", h)
    for bad in ("short1", "lettersonly", "12345678"):
        with pytest.raises(HTTPException):
            check_password_rules(bad)
    check_password_rules("good pass 1")


def test_tokens_expire_and_cannot_be_forged(monkeypatch):
    import jwt
    from triage import config
    from triage.security import create_token
    monkeypatch.setattr(config.settings, "secret_key", "k" * 40)
    class U: id, role, email = 7, "triager", "t@x.org"
    tok = create_token(U())
    claims = jwt.decode(tok, "k" * 40, algorithms=["HS256"])
    assert claims["sub"] == "7" and claims["exp"] > time.time()
    with pytest.raises(jwt.InvalidSignatureError):
        jwt.decode(tok, "other-key-" * 4, algorithms=["HS256"])
    monkeypatch.setattr(config.settings, "token_hours", -1)
    with pytest.raises(jwt.ExpiredSignatureError):
        jwt.decode(create_token(U()), "k" * 40, algorithms=["HS256"])


def test_drift_periods():
    from triage.services.drift import _period
    d = datetime(2012, 12, 31, tzinfo=timezone.utc)
    assert _period(d, "month") == (date(2012, 12, 1), date(2013, 1, 1))
    assert _period(d, "quarter") == (date(2012, 10, 1), date(2013, 1, 1))
    assert _period(datetime(2012, 2, 1), "quarter") == (date(2012, 1, 1), date(2012, 4, 1))


def test_settings_store(tmp_path):
    from triage import db
    from triage.services import settings_store as S
    db.configure(f"sqlite:///{tmp_path / 's.db'}"); db.init_db()
    with db.SessionLocal() as s:
        assert S.get(s, "retrain_holdout_days") == 91
        assert S.put(s, "retrain_use_base_data", "false") is False
        assert S.put(s, "retrain_holdout_days", "30") == 30
        s.commit()
        assert S.get(s, "retrain_holdout_days") == 30 and S.get(s, "retrain_use_base_data") is False
        with pytest.raises(ValueError):
            S.put(s, "drift_alert_drop", -1)
        with pytest.raises(KeyError):
            S.put(s, "unknown", 1)


def test_csv_import_maps_common_column_names():
    from triage.services import importers
    rows = importers.from_csv(b"bug_id,summary,bug_severity,component,description\n9,Crash on start,critical,Core,boom\n")
    assert rows[0]["external_id"] == "9" and rows[0]["title"] == "Crash on start"
    assert rows[0]["reporter_severity"] == "critical" and rows[0]["component"] == "Core"


def test_github_severity_from_labels():
    from triage.services.importers import severity_from_labels
    assert severity_from_labels(["bug", "severity: critical"]) == "critical"
    assert severity_from_labels(["priority/blocker"]) == "blocker"
    assert severity_from_labels([{"name": "Severity: High"}]) == "major"
    assert severity_from_labels(["enhancement", "docs"]) == ""
