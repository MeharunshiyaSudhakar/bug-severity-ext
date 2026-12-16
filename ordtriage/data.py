"""Module 1a: cleaning, deduplication and LEAK-FREE splitting.

Design rules (each one prevents a common cause of inflated results):
  * dedupe on normalised text BEFORE splitting -> no identical text in train and test
  * temporal split: train < val < test in time
  * cross-project split: test projects never appear in train/val
  * component vocabulary is fitted on TRAIN only
"""
from __future__ import annotations
import hashlib
import re
from pathlib import Path
import numpy as np
import pandas as pd

# Legacy Bugzilla names + Mozilla's S1-S4 scale (Mozilla migrated blocker/critical->S1, major->S2, normal->S3,
# minor/trivial->S4, so the 3 levels below are the same grouping as for the legacy names). "n/a" is dropped.
SEVERITY_MAP = {"trivial": 0, "minor": 0, "normal": 1, "major": 2, "critical": 2, "blocker": 2,
                "s4": 0, "s3": 1, "s2": 2, "s1": 2}
SEVERITY_NAMES = ["low", "medium", "high"]          # 0,1,2  (ordinal)
OTHER = "__other__"

_URL = re.compile(r"https?://\S+")
_HEX = re.compile(r"\b0x[0-9a-f]+\b")
_NUM = re.compile(r"\b\d{4,}\b")
_WS = re.compile(r"\s+")


def normalize_text(s: object) -> str:
    s = str(s).lower()
    s = _URL.sub(" url ", s)
    s = _HEX.sub(" hexaddr ", s)
    s = _NUM.sub(" bignum ", s)
    return _WS.sub(" ", s).strip()


def load_table(path: str | Path) -> pd.DataFrame:
    path = Path(path)
    if path.suffix == ".parquet":
        return pd.read_parquet(path)
    return pd.read_csv(path)


def _pick(df: pd.DataFrame, explicit: str | None, candidates: list[str], what: str) -> str | None:
    if explicit:
        if explicit not in df.columns:
            raise KeyError(f"{what} column '{explicit}' not in data; have {list(df.columns)}")
        return explicit
    for c in candidates:
        if c in df.columns:
            return c
    return None


def prepare(df: pd.DataFrame, *, severity_col: str | None = None, component_col: str | None = None,
            project_col: str | None = None, time_col: str | None = None,
            id_col: str | None = None, min_chars: int = 15, dedupe: bool = True) -> tuple[pd.DataFrame, dict]:
    """Return a clean frame with columns:
    report_id, text, text_key, severity (0/1/2), component, project, time."""
    sev = _pick(df, severity_col, ["severity", "severity_raw", "bug_severity"], "severity")
    comp = _pick(df, component_col, ["component"], "component")
    proj = _pick(df, project_col, ["product", "project", "source"], "project")
    tcol = _pick(df, time_col, ["created_at", "creation_time", "time", "date"], "time")
    idc = _pick(df, id_col, ["report_id", "id", "bug_id"], "id")
    if sev is None or comp is None:
        raise KeyError("data needs a severity column and a component column")
    rep = {"rows_in": int(len(df))}
    d = pd.DataFrame({
        "report_id": df[idc].astype(str) if idc else df.index.astype(str),
        "title": df["title"].fillna("") if "title" in df else "",
        "description": df["description"].fillna("") if "description" in df else "",
        "severity_raw": df[sev].astype("string").str.lower().str.strip(),
        "component": df[comp].astype("string").str.strip(),
        "project": df[proj].astype("string") if proj else "all",
    })
    if tcol:
        d["time"] = pd.to_datetime(df[tcol], errors="coerce", utc=True)
    else:
        d["time"] = pd.NaT
    rep["has_real_time"] = bool(d["time"].notna().any())
    if not rep["has_real_time"]:
        d["time"] = pd.to_datetime(np.arange(len(d)), unit="D", utc=True)  # row order as time proxy
    d["time"] = d["time"].fillna(d["time"].min())

    n = len(d)
    d = d[d["severity_raw"].isin(SEVERITY_MAP)].copy()          # drops enhancement + missing
    rep["dropped_non_defect_or_missing_severity"] = int(n - len(d))
    n = len(d)
    d = d[d["component"].notna() & (d["component"] != "")].copy()
    rep["dropped_missing_component"] = int(n - len(d))
    d["severity"] = d["severity_raw"].map(SEVERITY_MAP).astype(int)
    d["text"] = (d["title"].astype(str) + " . " + d["description"].astype(str)).str.strip()
    norm = d["text"].map(normalize_text)
    n = len(d)
    d = d[norm.str.len() >= min_chars].copy()
    norm = norm.loc[d.index]
    rep["dropped_too_short"] = int(n - len(d))
    d["text_key"] = norm.map(lambda s: hashlib.sha1(s.encode()).hexdigest())
    n = len(d)
    d = d.sort_values(["time", "report_id"], kind="stable")
    if dedupe:   # dedupe=False exists ONLY to measure how much duplicates inflate random-split scores
        d = d.drop_duplicates("text_key", keep="first")
    rep["duplicates_removed"] = int(n - len(d))
    rep["dedupe"] = dedupe
    d = d.drop(columns=["severity_raw"]).reset_index(drop=True)
    d["project"] = d["project"].astype(str)
    d["component"] = d["component"].astype(str)
    rep["rows_out"] = int(len(d))
    rep["severity_distribution"] = {SEVERITY_NAMES[k]: int(v) for k, v in
                                    d["severity"].value_counts().sort_index().items()}
    return d[["report_id", "text", "text_key", "severity", "component", "project", "time"]], rep


# ----------------------------------------------------------------- splits
def temporal_split(df: pd.DataFrame, val_frac: float = 0.1, test_frac: float = 0.2):
    d = df.sort_values(["time", "report_id"], kind="stable").reset_index(drop=True)
    n = len(d)
    n_test, n_val = int(round(n * test_frac)), int(round(n * val_frac))
    n_train = n - n_val - n_test
    return d.iloc[:n_train].copy(), d.iloc[n_train:n_train + n_val].copy(), d.iloc[n_train + n_val:].copy()


def cross_project_split(df: pd.DataFrame, test_projects: list[str], val_frac: float = 0.1):
    missing = set(test_projects) - set(df["project"])
    if missing:
        raise ValueError(f"test projects not in data: {sorted(missing)}")
    test = df[df["project"].isin(test_projects)].copy()
    rest = df[~df["project"].isin(test_projects)].sort_values(["time", "report_id"], kind="stable")
    n_val = int(round(len(rest) * val_frac))
    return rest.iloc[:len(rest) - n_val].copy(), rest.iloc[len(rest) - n_val:].copy(), test.reset_index(drop=True)


def assert_no_leakage(train, val, test, *, mode: str, test_projects: list[str] | None = None) -> dict:
    """Raise AssertionError on any leak; return a report to ship with the paper."""
    rep = {"mode": mode, "n_train": len(train), "n_val": len(val), "n_test": len(test)}
    for a, b, name in [(train, val, "train/val"), (train, test, "train/test"), (val, test, "val/test")]:
        inter = set(a["text_key"]) & set(b["text_key"])
        rep[f"text_overlap_{name}"] = len(inter)
        assert not inter, f"{len(inter)} identical texts shared between {name}"
    assert not (set(train["report_id"]) & set(test["report_id"])), "report_id shared train/test"
    if mode == "temporal":
        assert train["time"].max() <= val["time"].min() <= val["time"].max() <= test["time"].min(), \
            "temporal order violated"
        rep["train_end"], rep["test_start"] = str(train["time"].max()), str(test["time"].min())
    elif mode == "cross_project":
        assert test_projects, "test_projects required"
        assert not (set(train["project"]) | set(val["project"])) & set(test_projects), "test project in train/val"
        rep["test_projects"] = list(test_projects)
    rep["verdict"] = "PASS"
    return rep


def fit_component_vocab(train: pd.DataFrame, min_count: int = 20) -> list[str]:
    vc = train["component"].value_counts()
    return sorted(vc[vc >= min_count].index.tolist())


def apply_component_vocab(df: pd.DataFrame, vocab: list[str]) -> pd.DataFrame:
    d = df.copy()
    d["component_g"] = np.where(d["component"].isin(vocab), d["component"], OTHER)
    return d


def rolling_origin_split(df: pd.DataFrame, train_frac: float, val_frac: float = 0.08, test_frac: float = 0.12):
    """Train on the oldest train_frac, validate on the next val_frac, test on the next test_frac (time-ordered)."""
    d = df.sort_values(["time", "report_id"], kind="stable").reset_index(drop=True)
    n = len(d)
    a, b = int(n * train_frac), int(n * (train_frac + val_frac))
    c = min(n, int(n * (train_frac + val_frac + test_frac)))
    return d.iloc[:a].copy(), d.iloc[a:b].copy(), d.iloc[b:c].copy()
