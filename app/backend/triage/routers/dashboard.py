"""Analytics: volumes, severity mix, model-triager agreement, the second-look flag, time to triage."""
from __future__ import annotations
from fastapi import APIRouter, Depends
import numpy as np
import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload
from ..db import get_db
from ..models import ImportJob, Prediction, Report, User
from ..security import require
from ..services.drift import _seen_prediction
from ordtriage.data import SEVERITY_MAP

router = APIRouter(prefix="/api", tags=["dashboard"])
LV = ["low", "medium", "high"]


def _num(x):
    return None if x is None or (isinstance(x, float) and np.isnan(x)) else round(float(x), 4)


@router.get("/dashboard")
def dashboard(project_id: int | None = None, db: Session = Depends(get_db), _=Depends(require("triager"))):
    """Figures for the dashboard: volumes by source, severity mix, model-triager agreement, second-look flag precision, time to triage, components, triagers."""
    stmt = select(Report).options(selectinload(Report.predictions).defer(Prediction.explanation).defer(Prediction.scores), selectinload(Report.decisions))
    if project_id:
        stmt = stmt.where(Report.project_id == project_id)
    reps = db.scalars(stmt).all()
    users = {u.id: u.name for u in db.scalars(select(User)).all()}
    rows = []
    for r in reps:
        p = _seen_prediction(r)
        d0 = r.decisions[0] if r.decisions else None
        dl = r.decisions[-1] if r.decisions else None
        rows.append({"filed": r.filed_at, "source": r.source, "component": r.component or "(none)", "status": r.status,
                     "pred": None if p is None else p.level, "flag": bool(p and p.second_look),
                     "filed_level": SEVERITY_MAP.get((r.reporter_severity or "").lower()),
                     "dec": None if dl is None else dl.level, "triager": None if dl is None else users.get(dl.triager_id, "?"),
                     "hours": None if d0 is None else (d0.created_at.replace(tzinfo=None) - r.filed_at.replace(tzinfo=None)).total_seconds() / 3600})
    df = pd.DataFrame(rows, columns=["filed", "source", "component", "status", "pred", "flag", "filed_level", "dec", "triager", "hours"])
    if df.empty:
        return {"empty": True}
    df["filed"] = pd.to_datetime(df["filed"], utc=True)
    tri = df[df["dec"].notna() & df["pred"].notna()].copy()
    tri["dec"] = tri["dec"].astype(int); tri["pred"] = tri["pred"].astype(int)
    span_days = (df["filed"].max() - df["filed"].min()).days
    freq = "W" if span_days <= 26 * 7 else "M"
    per = df["filed"].dt.tz_convert(None).dt.to_period(freq)
    vol = df.groupby([per, "source"]).size().unstack(fill_value=0).sort_index()
    full = pd.period_range(vol.index.min(), vol.index.max(), freq=freq)
    vol = vol.reindex(full, fill_value=0)                       # periods without reports count as 0 ...
    tot = vol.sum(axis=1).to_numpy()
    labels, rows, gaps, i = [], [], [], 0
    while i < len(full):                                        # ... but a long empty stretch becomes one marked break
        j = i
        while j < len(full) and tot[j] == 0:
            j += 1
        if j - i >= 6:
            gaps.append({"index": len(labels), "from": str(full[i].start_time.date()), "to": str(full[j - 1].start_time.date()),
                         "periods": int(j - i)})
            labels.append(str(full[i].start_time.date())); rows.append([0] * len(vol.columns)); i = j
            continue
        labels.append(str(full[i].start_time.date())); rows.append(vol.iloc[i].astype(int).tolist()); i += 1
    volume = {"unit": "week" if freq == "W" else "month", "labels": labels,
              "series": {s: [r[k] for r in rows] for k, s in enumerate(vol.columns)}, "gaps": gaps}
    cm = np.zeros((3, 3), int)
    for a, b in zip(tri["pred"], tri["dec"]):
        cm[a, b] += 1
    # second-look flag: among triaged reports whose reporter filed a severity
    fl = tri[tri["filed_level"].notna()]
    changed = fl["dec"] != fl["filed_level"].astype(int)
    flag_stats = {"reports_with_filed_severity": int(len(fl)), "changed_by_triager": int(changed.sum()),
                  "flagged": int(fl["flag"].sum()),
                  "precision": _num(changed[fl["flag"]].mean()) if fl["flag"].any() else None,
                  "recall": _num(fl["flag"][changed].mean()) if changed.any() else None,
                  "base_rate": _num(changed.mean()) if len(fl) else None}
    # replayed history has no real triage times (its decision time is the last severity change), so leave it out
    live = df["hours"].notna() & (df["source"] != "replay")
    h = df.loc[live, "hours"]
    tper = df[live].groupby(per[live])["hours"].median().sort_index()
    comp = (tri.groupby("component").agg(n=("dec", "size"), high=("dec", lambda s: (s == 2).mean()),
                                         agreement=("dec", lambda s: (s == tri.loc[s.index, "pred"]).mean()))
            .sort_values("n", ascending=False).head(10))
    by_triager = (tri.groupby("triager").agg(n=("dec", "size"), agreement=("dec", lambda s: (s == tri.loc[s.index, "pred"]).mean()))
                  .sort_values("n", ascending=False))
    open_ = df[df["status"] == "new"]
    return {
        "totals": {"reports": int(len(df)), "open": int(len(open_)), "triaged": int((df["status"] == "triaged").sum()),
                   "open_high": int((open_["pred"] == 2).sum()), "open_flagged": int(open_["flag"].sum()),
                   "imports": int(db.query(ImportJob).count()), "first": str(df["filed"].min().date()), "last": str(df["filed"].max().date())},
        "volume": volume,
        "predicted_mix": [int((df["pred"] == k).sum()) for k in range(3)],
        "decided_mix": [int((tri["dec"] == k).sum()) for k in range(3)],
        "agreement": _num((tri["pred"] == tri["dec"]).mean()) if len(tri) else None,
        "within_one_level": _num((abs(tri["pred"] - tri["dec"]) <= 1).mean()) if len(tri) else None,
        "confusion": {"rows_predicted_cols_decided": cm.tolist(), "labels": LV},
        "second_look": flag_stats,
        "time_to_triage_hours": {"n": int(len(h)), "excluded_replay": int((df["hours"].notna() & (df["source"] == "replay")).sum()), "median": _num(h.median()) if len(h) else None,
                                 "p90": _num(h.quantile(0.9)) if len(h) else None,
                                 "within_24h": _num((h <= 24).mean()) if len(h) else None,
                                 "by_period": {"labels": [str(p.start_time.date()) for p in tper.index], "median": [_num(v) for v in tper]}},
        "components": [{"component": k, "n": int(v.n), "share_high": _num(v.high), "agreement": _num(v.agreement)} for k, v in comp.iterrows()],
        "triagers": [{"triager": k, "decisions": int(v.n), "agreement": _num(v.agreement)} for k, v in by_triager.iterrows()],
    }
