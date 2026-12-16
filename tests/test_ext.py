import json
import numpy as np
import pandas as pd
import pytest
from ext.history import parse_bug, fetch_batch
from ext.labels import level, timelines, summarize
from ext import drift as R


# ---------------------------------------------------------------- history
BUG = {"id": 7, "history": [
    {"when": "2021-01-02T00:00:00Z", "who": "a@b.c", "changes": [
        {"field_name": "severity", "removed": "--", "added": "S3"},
        {"field_name": "cc", "removed": "", "added": "x@y.z"}]},
    {"when": "2021-01-05T00:00:00Z", "who": "d@e.f", "changes": [
        {"field_name": "bug_severity", "removed": "S3", "added": "S2"}]},
]}


def test_parse_bug_keeps_fields_drops_who():
    rows = parse_bug(BUG)
    assert [r["field"] for r in rows] == ["severity", "severity"]
    assert all("who" not in r for r in rows)
    assert rows[1]["added"] == "S2"


def test_fetch_batch_bisects_on_error():
    bad = 13

    def fake(url):
        ids = [int(x) for x in url.split("/rest/bug/")[1].split("/")[0:1]]
        ids += [int(p.split("=")[1]) for p in url.split("?")[1].split("&") if p]
        if bad in ids:
            return {"error": True, "code": 401}
        return {"bugs": [{"id": i, "history": []} for i in ids]}

    got, failed = fetch_batch(list(range(10, 18)), fetch=fake)
    assert failed == [bad]
    assert sorted(got) == [10, 11, 12, 14, 15, 16, 17]


# ---------------------------------------------------------------- labels
def test_level():
    assert level("S1") == 2 and level("normal") == 1 and level("minor") == 0
    assert np.isnan(level("--")) and np.isnan(level("enhancement"))


def _changes(rows):
    return pd.DataFrame(rows, columns=["bug_id", "when", "field", "removed", "added"])


def test_timelines_cases():
    bugs = pd.DataFrame({"bug_id": [1, 2, 3, 4],
                         "creation_time": ["2021-01-01T00:00:00Z"] * 4,
                         "severity": ["S2", "normal", "S4", "S3"]})
    ch = _changes([
        (1, "2021-01-02T00:00:00Z", "severity", "--", "S3"),      # unset at filing, set S3 after 24h, raised to S2
        (1, "2021-01-05T00:00:00Z", "severity", "S3", "S2"),
        (3, "2021-01-01T06:00:00Z", "severity", "major", "S4"),   # filed high, lowered to low
        (4, "2021-01-03T00:00:00Z", "priority", "--", "P2"),      # no severity change
    ])
    t = timelines(bugs, ch).set_index("bug_id")
    assert not t.loc[1, "filed_with_severity"] and t.loc[1, "first_set_raw"] == "S3"
    assert t.loc[1, "hours_to_first_set"] == pytest.approx(24.0)
    assert t.loc[1, "first_vs_final"] == 1 and t.loc[1, "n_level_changes"] == 1
    assert t.loc[2, "filed_with_severity"] and t.loc[2, "n_severity_changes"] == 0   # never changed
    assert t.loc[2, "hours_to_first_set"] == 0
    assert t.loc[3, "first_set_level"] == 2 and t.loc[3, "final_level"] == 0 and t.loc[3, "first_vs_final"] == -1
    assert t.loc[4, "first_vs_final"] == 0 and t.loc[4, "n_severity_changes"] == 0
    s = summarize(t.reset_index())
    assert s["n_bugs"] == 4
    assert s["first_equals_final"] == pytest.approx(0.5)
    assert s["filed_with_severity"] == pytest.approx(0.75)
    json.dumps(s)                                                   # serialisable


def test_history_last_vs_snapshot_mismatch_flagged():
    bugs = pd.DataFrame({"bug_id": [5], "creation_time": ["2021-01-01T00:00:00Z"], "severity": ["S1"]})
    ch = _changes([(5, "2021-02-01T00:00:00Z", "severity", "S3", "S4")])   # history ends low, snapshot says high
    t = timelines(bugs, ch)
    assert summarize(t)["history_last_differs_from_snapshot"] == 1.0


# ---------------------------------------------------------------- drift
def _synthetic(n=2400, seed=0):
    """Three classes whose cue words change half way: a model trained early loses the new cue words."""
    rng = np.random.default_rng(seed)
    t = pd.date_range("2020-01-01", periods=n, freq="8h", tz="UTC")
    y = rng.integers(0, 3, n)
    early = {0: "typo cosmetic", 1: "wrong layout", 2: "crash hang"}
    late = {0: "tooltip spacing", 1: "broken filter", 2: "segfault dataloss"}
    filler = ["page", "button", "window", "menu", "tab", "panel"]
    txt = []
    for i in range(n):
        cue = (early if i < n // 2 else late)[y[i]]
        txt.append(f"{cue} {' '.join(rng.choice(filler, 4))}")
    return pd.DataFrame({"report_id": [str(i) for i in range(n)], "text": txt, "severity": y, "time": t,
                         "text_key": [str(i) for i in range(n)], "component": "c", "project": "p"})


def test_drift_retraining_beats_static_on_synthetic_shift():
    df = _synthetic()
    start = df["time"].iloc[len(df) // 3]
    win, pr = R.run(df, start, freq="MS", window_days=120, max_features=5000, min_test=50, log=lambda *_: None)
    assert set(win.strategy) == {"static", "recal", "expanding", "sliding"}
    assert len(pr["y_true"]) == len(pr["static"]) == len(pr["expanding"])
    late = win[win["start"] >= df["time"].iloc[len(df) // 2 + 200].date().isoformat()]
    f = late.groupby("strategy")["macro_f1"].mean()
    assert f["expanding"] > f["static"] + 0.2
    assert late[late.strategy == "static"]["oov"].mean() > late[late.strategy == "expanding"]["oov"].mean()


def test_windows_cover_test_period_once():
    df = _synthetic(600)
    start = df["time"].iloc[200]
    w = R.make_windows(df["time"], start, "MS")
    assert w[0][0] == start and w[-1][1] > df["time"].max()
    assert all(a[1] == b[0] for a, b in zip(w, w[1:]))
