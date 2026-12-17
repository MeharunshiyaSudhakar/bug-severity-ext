"""System case study for the paper (RQ4): replay the MSR 2013 test period through the running system and record what
the drift monitor, the dashboard and one retraining with its hold-out check report.

  python scripts/system_case_study.py            (about two minutes)

Uses a temporary database; writes results/system_case/summary.json. Every number the paper gives about the system in
use comes from that file."""
from __future__ import annotations
import json, os, sys, tempfile, time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "app" / "backend"
OUT = ROOT / "results" / "system_case"


def main():
    tmp = Path(tempfile.mkdtemp(prefix="triage-case-"))
    os.environ["TRIAGE_DATA_DIR"] = str(tmp)
    os.environ.pop("DATABASE_URL", None)
    art = tmp / "artifacts"; art.mkdir()
    for f in (BACKEND / "artifacts").iterdir():                 # shipped models only
        if not f.name.startswith("retrain-"):
            (art / f.name).write_bytes(f.read_bytes())
    os.environ["TRIAGE_ARTIFACTS"] = str(art)
    sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(BACKEND))
    from fastapi.testclient import TestClient
    from triage import cli
    from triage.main import create_app

    cli.main(["init"]); cli.main(["demo-data"])
    t0 = time.time(); cli.main(["replay"]); replay_s = time.time() - t0
    with TestClient(create_app(serve_frontend=False)) as c:
        tok = c.post("/api/auth/login", json={"email": "admin@demo.local", "password": "demo1234"}).json()["access_token"]
        h = {"Authorization": f"Bearer {tok}"}
        projects = c.get("/api/projects", headers=h).json()
        msr = next(p for p in projects if p["key"] == "MSR")
        reports = c.get("/api/reports", headers=h, params={"project_id": msr["id"], "size": 1}).json()["total"]
        triaged = c.get("/api/reports", headers=h, params={"project_id": msr["id"], "status": "triaged", "size": 1}).json()["total"]
        drift = c.get("/api/drift", headers=h, params={"project_id": msr["id"]}).json()
        dash = c.get("/api/dashboard", headers=h, params={"project_id": msr["id"]}).json()
        t1 = time.time(); r = c.post("/api/models/retrain", headers=h); assert r.status_code in (200, 202), r.text
        while True:
            vs = c.get("/api/models", headers=h).json()
            if not any(v["status"] == "training" for v in vs):
                break
            if time.time() - t1 > 1800:
                raise TimeoutError("retraining took over 30 minutes")
            time.sleep(3)
        cand = next(v for v in vs if v["name"].startswith("retrain-"))
        detail = c.get(f"/api/models/{cand['id']}", headers=h).json()
    out = {
        "_source": "scripts/system_case_study.py on a fresh temporary database: demo data, MSR 2013 test-period replay, "
                   "drift monitor, dashboard, one retraining (" + datetime.now(timezone.utc).strftime("%Y-%m-%d") + ")",
        "replay": {"reports": reports, "triaged": triaged, "seconds": round(replay_s, 1),
                   "note": "reports of the MSR 2013 test period (after the shipped model's training data); the real final "
                           "severity of each report is recorded as the triager's decision; the newest reports are left untriaged"},
        "drift_monitor": drift,
        "dashboard": dash,
        "retraining": {"version": cand["name"], "status": cand["status"], "notes": cand.get("notes"),
                       "wall_seconds": round(time.time() - t1, 1), "detail": detail},
    }
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "summary.json").write_text(json.dumps(out, indent=1, default=str) + "\n")
    hc = detail.get("holdout_check") or detail.get("metrics", {}).get("holdout_check")
    print("replay:", reports, "reports,", triaged, "triaged;", len(drift.get("periods", [])), "drift periods;",
          "retraining", cand["status"], "check:", json.dumps(hc)[:300])


if __name__ == "__main__":
    main()
