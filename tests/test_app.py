import sys
from pathlib import Path
import numpy as np
import pandas as pd
import pytest
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app" / "backend"))
from triage_model import TriageModel


def _frame(n, seed):
    rng = np.random.default_rng(seed)
    cue = {0: "typo cosmetic label", 1: "wrong layout option", 2: "crash hang dataloss"}
    y = rng.integers(0, 3, n)
    txt = [f"{cue[k]} {' '.join(rng.choice(['page', 'button', 'menu', 'tab'], 3))}" for k in y]
    return pd.DataFrame({"report_id": [f"r{seed}-{i}" for i in range(n)], "text": txt, "severity": y, "component": "ui",
                         "time": pd.date_range("2020-01-01", periods=n, freq="h", tz="UTC")})


def test_triage_model_predicts_and_explains():
    tr, va = _frame(600, 1), _frame(200, 2)
    filed_tr, filed_va = tr["severity"].to_numpy().copy(), va["severity"].to_numpy().copy()
    filed_tr[:60] = 1; filed_va[:20] = 1
    m = TriageModel(Cs=(0.1,), n_similar_pool=100).fit(tr, va, filed_tr, filed_va)
    r = m.predict("app crash hang with dataloss", reporter_severity="minor")
    assert r["severity"] == "high"
    assert r["boundary"] == "medium | high"
    assert any(t["term"].startswith("crash") or t["term"].startswith("hang") for t in r["toward_higher"])
    assert r["similar"] and r["similar"][0]["severity"] == "high"
    assert r["review"]["reporter_level"] == "low" and r["review"]["model_agrees"] is False and "flag" in r["review"]
    assert 0 <= r["validation_accuracy_at_this_confidence"] <= 1
    assert m.predict("typo in label")["severity"] == "low"


def test_api_contract(tmp_path, monkeypatch):
    pytest.importorskip("fastapi"); pytest.importorskip("httpx")
    import joblib, json
    m = TriageModel(Cs=(0.1,), n_similar_pool=50).fit(_frame(300, 3), _frame(100, 4))
    joblib.dump(m, tmp_path / "t.joblib"); (tmp_path / "t.json").write_text(json.dumps({"name": "t"}))
    monkeypatch.setenv("TRIAGE_MODEL", "t"); monkeypatch.setenv("TRIAGE_ARTIFACTS", str(tmp_path))
    import importlib, api
    importlib.reload(api)
    from fastapi.testclient import TestClient
    c = TestClient(api.app)
    assert c.post("/api/predict", json={"title": "crash hang dataloss"}).json()["severity"] == "high"
    assert c.post("/api/predict", json={"title": "x"}).status_code == 422
