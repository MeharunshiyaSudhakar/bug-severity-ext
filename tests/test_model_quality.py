"""Model tests: reproducibility, leakage protection, and a regression check of the shipped model."""
import sys
from pathlib import Path
import numpy as np
import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "app" / "backend")); sys.path.insert(0, str(ROOT / "tests"))
from ordtriage import data as D, metrics as M
from ordtriage.data import SEVERITY_MAP
from test_app import _frame
from triage_model import TriageModel


def _fit(seed=0):
    tr, va = _frame(600, 1), _frame(200, 2)
    f_tr, f_va = tr["severity"].to_numpy().copy(), va["severity"].to_numpy().copy()
    f_tr[:60] = 1; f_va[:20] = 1
    return TriageModel(Cs=(0.03, 0.1), n_similar_pool=100, seed=seed).fit(tr, va, f_tr, f_va)


def test_training_is_reproducible():
    a, b = _fit(), _fit()
    assert a.C == b.C and np.allclose(a.thresholds, b.thresholds)
    texts = _frame(300, 9)["text"]
    assert (a.predict_levels(texts) == b.predict_levels(texts)).all()
    assert a.predict("crash hang dataloss menu") == b.predict("crash hang dataloss menu")
    assert a.reliability == b.reliability and a.change["threshold"] == b.change["threshold"]


def test_batch_and_level_predictions_agree():
    m = _fit()
    texts = list(_frame(50, 4)["text"])
    full = m.predict_many([(t, "", "ui", None) for t in texts])
    assert [r["level"] for r in full] == m.predict_levels([t + " . " for t in texts]).tolist()


def _raw(n, start, seed, dup_from=None):
    rng = np.random.default_rng(seed)
    t = pd.date_range(start, periods=n, freq="D", tz="UTC")
    titles = [f"report {seed}-{i} {' '.join(rng.choice(['crash', 'typo', 'layout', 'menu', 'page'], 3))}" for i in range(n)]
    if dup_from is not None:
        titles[-5:] = dup_from[:5]                       # five later reports repeat earlier text
    return pd.DataFrame({"report_id": [f"{seed}-{i}" for i in range(n)], "title": titles, "description": "",
                         "severity": rng.choice(["minor", "normal", "major"], n), "component": "ui", "created_at": t})


def test_dedup_before_split_removes_cross_split_duplicates():
    a = _raw(300, "2020-01-01", 1)
    b = _raw(100, "2021-06-01", 2, dup_from=list(a["title"]))
    df, rep = D.prepare(pd.concat([a, b], ignore_index=True))
    assert rep["duplicates_removed"] >= 5
    tr, va, te = D.temporal_split(df, 0.1, 0.2)
    assert D.assert_no_leakage(tr, va, te, mode="temporal")["verdict"] == "PASS"


def test_leakage_assertion_catches_shared_text():
    df, _ = D.prepare(_raw(300, "2020-01-01", 3))
    tr, va, te = D.temporal_split(df, 0.1, 0.2)
    te = pd.concat([te, tr.head(3)])                    # put training rows into the test set
    with pytest.raises(AssertionError):
        D.assert_no_leakage(tr, va, te, mode="temporal")


def test_temporal_split_is_ordered():
    df, _ = D.prepare(_raw(300, "2020-01-01", 4))
    tr, va, te = D.temporal_split(df, 0.1, 0.2)
    assert tr["time"].max() <= va["time"].min() and va["time"].max() <= te["time"].min()


SHIPPED = ROOT / "app" / "backend" / "artifacts" / "msr2013.joblib"
REPLAY = ROOT / "app" / "backend" / "demo" / "msr2013_replay.csv.gz"


@pytest.mark.skipif(not (SHIPPED.exists() and REPLAY.exists()), reason="shipped model or demo data not present")
def test_shipped_model_regression():
    """The shipped model on the 5,000 held-out MSR reports in the demo file (all after its training period).
    Numbers fixed when the model was shipped; a change means the model file or the code changed."""
    import joblib
    m = joblib.load(SHIPPED)
    d = pd.read_csv(REPLAY, dtype={"report_id": str, "title": str, "description": str})
    d = d[d["sev_final"].str.lower().isin(SEVERITY_MAP)]
    assert pd.to_datetime(d["created_at"], utc=True).min() >= pd.Timestamp("2011-02-16", tz="UTC")   # out of sample
    y = d["sev_final"].str.lower().map(SEVERITY_MAP).to_numpy()
    p = m.predict_levels((d["title"].fillna("") + " . " + d["description"].fillna("")).str.strip())
    r = M.fast_metrics(y, p)
    assert len(d) == 5000
    assert abs(r["macro_f1"] - 0.5493) < 5e-4 and abs(r["accuracy"] - 0.7968) < 5e-4
