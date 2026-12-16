"""Severity label timelines from Bugzilla history.

For every bug we reconstruct the severity value it had over time, starting at filing:
  filing value  = the 'removed' value of the first severity change (or the current value if it never changed)
  first-set     = the first value in the timeline that is a real severity (S1-S4 or a legacy name),
                  with the time it was set (the filing time if the reporter set it)
  final         = the severity in the BugsRepo snapshot, i.e. the label used in the EMSE paper
Severity values are mapped to the paper's three ordered levels: low (S4/minor/trivial), medium (S3/normal) and
high (S1/S2/major/critical/blocker). '--' (not set) and anything else count as unset.
"""
from __future__ import annotations
import numpy as np
import pandas as pd
from ordtriage.data import SEVERITY_MAP

UNSET = {"", "--", "n/a", "nan", "none"}


def level(v) -> float:
    """3-level ordinal value, or NaN when the value is not a real severity."""
    s = str(v).strip().lower()
    return float(SEVERITY_MAP[s]) if s in SEVERITY_MAP else np.nan


def timelines(bugs: pd.DataFrame, changes: pd.DataFrame) -> pd.DataFrame:
    """bugs: bug_id, creation_time, severity (snapshot).  changes: bug_id, when, field, removed, added.
    Returns one row per bug with the label-timeline fields described in the module docstring."""
    sev = changes[changes["field"] == "severity"].copy()
    sev["when"] = pd.to_datetime(sev["when"], utc=True, errors="coerce")
    sev = sev.sort_values(["bug_id", "when"], kind="stable")
    by_bug = {k: g for k, g in sev.groupby("bug_id", sort=False)}
    rows = []
    for b in bugs.itertuples(index=False):
        created = pd.to_datetime(b.creation_time, utc=True, errors="coerce")
        g = by_bug.get(b.bug_id)
        if g is None or g.empty:
            seq = [(created, str(b.severity))]                     # never changed: filed with today's value
        else:
            seq = [(created, str(g["removed"].iloc[0]))] + list(zip(g["when"], g["added"].astype(str)))
        lv = [level(v) for _, v in seq]
        set_idx = next((i for i, x in enumerate(lv) if not np.isnan(x)), None)
        first_level = lv[set_idx] if set_idx is not None else np.nan
        hours = ((seq[set_idx][0] - created).total_seconds() / 3600.0) if set_idx is not None else np.nan
        # level changes after the first real severity (ignores raw renames within the same level, e.g. S1 -> S2)
        real = [x for x in lv[set_idx:] if not np.isnan(x)] if set_idx is not None else []
        n_level = sum(1 for a, c in zip(real, real[1:]) if a != c)
        final_level = level(b.severity)
        hist_last = lv[-1]
        rows.append({
            "bug_id": b.bug_id,
            "filing_raw": seq[0][1],
            "filed_with_severity": not np.isnan(lv[0]),
            "first_set_raw": seq[set_idx][1] if set_idx is not None else "",
            "first_set_level": first_level,
            "hours_to_first_set": hours,
            "final_raw": str(b.severity),
            "final_level": final_level,
            "history_last_level": hist_last,
            "n_severity_changes": len(seq) - 1,
            "hours_to_last_change": ((seq[-1][0] - created).total_seconds() / 3600.0) if len(seq) > 1 else 0.0,
            "n_level_changes": n_level,
            "first_vs_final": (np.sign(final_level - first_level)
                               if not (np.isnan(first_level) or np.isnan(final_level)) else np.nan),
        })
    return pd.DataFrame(rows)


def summarize(t: pd.DataFrame) -> dict:
    """Headline numbers for the label study (only bugs whose final label is a real severity)."""
    t = t[t["final_level"].notna()]
    n = len(t)
    have_first = t["first_set_level"].notna()
    agree = (t.loc[have_first, "first_set_level"] == t.loc[have_first, "final_level"])
    names = ["low", "medium", "high"]
    trans = pd.crosstab(t.loc[have_first, "first_set_level"].map(lambda x: names[int(x)]),
                        t.loc[have_first, "final_level"].map(lambda x: names[int(x)]))
    h = t.loc[have_first, "hours_to_first_set"]
    return {
        "n_bugs": int(n),
        "filed_with_severity": float(t["filed_with_severity"].mean()),
        "first_set_found": float(have_first.mean()),
        "first_equals_final": float(agree.mean()),
        "first_to_final_up": float((t.loc[have_first, "first_vs_final"] > 0).mean()),
        "first_to_final_down": float((t.loc[have_first, "first_vs_final"] < 0).mean()),
        "hours_to_first_set_median": float(h.median()),
        "set_within_24h": float((h <= 24).mean()),
        "set_within_7d": float((h <= 24 * 7).mean()),
        "history_last_differs_from_snapshot": float(
            ((t["history_last_level"] != t["final_level"]) & t["history_last_level"].notna()).mean()),
        "transitions_first_to_final": {r: {c: int(v) for c, v in row.items()} for r, row in trans.iterrows()},
    }
