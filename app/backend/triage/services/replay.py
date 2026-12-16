"""Replay a project's real history through the system, as if it had been running: reports arrive on their real
filing dates, the active model predicts them, and the real final severity is recorded as the triager's decision.

Used for the demo and to test monitoring and retraining on real data (the shipped demo file holds MSR 2013
reports from after the shipped model's training period, so every prediction is out-of-sample)."""
from __future__ import annotations
import secrets
from pathlib import Path
from datetime import datetime, timedelta, timezone
import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..models import Decision, Project, Report, User
from ..security import hash_password
from . import predictor
from ordtriage.data import SEVERITY_MAP

REPLAY_USER = "replay@demo.local"


def replay(db: Session, path, project_key: str = "MSR", project_name: str = "Eclipse and Mozilla (MSR 2013 replay)",
           leave_open: int = 40, limit: int | None = None) -> dict:
    proj = db.scalar(select(Project).where(Project.key == project_key))
    if proj is None:
        proj = Project(key=project_key, name=project_name, tracker="manual", source_config={"replay": Path(str(path)).name})
        db.add(proj); db.flush()
    bot = db.scalar(select(User).where(User.email == REPLAY_USER))
    if bot is None:                       # a non-login account that owns the replayed decisions
        bot = User(email=REPLAY_USER, name="History replay", role="triager", is_active=False,
                   password_hash=hash_password(secrets.token_urlsafe(24)))
        db.add(bot); db.flush()
    d = pd.read_csv(path, dtype={"report_id": str, "title": str, "description": str}, low_memory=False)
    d = d[d["sev_final"].str.lower().isin(SEVERITY_MAP)].copy()
    d["t"] = pd.to_datetime(d["created_at"], utc=True, format="mixed")
    d = d.sort_values("t")
    if limit:
        d = d.head(limit)
    have = set(db.scalars(select(Report.external_id).where(Report.project_id == proj.id)).all())
    d = d[~d["report_id"].isin(have)]
    reps = []
    for r in d.itertuples(index=False):
        filed = r.t.to_pydatetime()
        reps.append(Report(project_id=proj.id, external_id=r.report_id, title=str(r.title)[:500],
                           description="" if pd.isna(r.description) else str(r.description),
                           component="" if pd.isna(r.component) else str(r.component),
                           reporter_severity="" if pd.isna(r.sev_first) else str(r.sev_first).lower(),
                           source="replay", filed_at=filed, created_at=filed))
    db.add_all(reps); db.flush()
    preds = predictor.predict_and_store_many(db, reps)
    n_open = min(leave_open, len(reps))
    agreed = 0
    for i, (rep, p, row) in enumerate(zip(reps, preds, d.itertuples(index=False))):
        p.created_at = rep.filed_at
        if i >= len(reps) - n_open:
            continue
        level = SEVERITY_MAP[str(row.sev_final).lower()]
        when = rep.filed_at + timedelta(hours=1)
        if "sev_final_when" in d.columns and not pd.isna(row.sev_final_when):
            w = datetime.fromtimestamp(float(row.sev_final_when), tz=timezone.utc)
            when = max(when, w)
        db.add(Decision(report_id=rep.id, triager_id=bot.id, level=level, agreed_with_model=p.level == level,
                        comment="replayed from history", created_at=when))
        rep.status = "triaged"; agreed += p.level == level
    db.commit()
    n_dec = len(reps) - n_open
    return {"project": project_key, "imported": len(reps), "triaged": n_dec, "left_open": n_open,
            "agreement": round(agreed / n_dec, 4) if n_dec else None}
