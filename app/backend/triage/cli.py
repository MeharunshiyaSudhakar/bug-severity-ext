"""Command-line set-up.

  python -m triage.cli init                                                        (tables + model registry)
  python -m triage.cli create-admin --email you@example.com --name "Your Name"     (asks for the password)
  python -m triage.cli create-project --key FX --name Firefox --tracker bugzilla --product Firefox
  python -m triage.cli demo-data                                                   (sample users and project)
  python -m triage.cli replay [--file demo/msr2013_replay.csv.gz] [--leave-open 40] (real history for the demo)
Run from app/backend."""
from __future__ import annotations
import argparse, getpass, os, sys
from sqlalchemy import select
from .db import SessionLocal, init_db
from .models import Project, User
from .security import hash_password
from .config import BACKEND


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m triage.cli")
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("create-admin"); a.add_argument("--email", required=True); a.add_argument("--name", required=True)
    a.add_argument("--password", help="omit to be asked (safer)")
    a.add_argument("--password-env", help="read the password from this environment variable (used by Docker)")
    p = sub.add_parser("create-project"); p.add_argument("--key", required=True); p.add_argument("--name", required=True)
    p.add_argument("--tracker", default="manual", choices=["manual", "bugzilla", "github"])
    p.add_argument("--product"); p.add_argument("--repo")
    sub.add_parser("init", help="create the tables and register the model files")
    sub.add_parser("demo-data")
    r = sub.add_parser("replay"); r.add_argument("--file", default=str(BACKEND / "demo" / "msr2013_replay.csv.gz"))
    r.add_argument("--project", default="MSR"); r.add_argument("--leave-open", type=int, default=40)
    r.add_argument("--limit", type=int)
    a = ap.parse_args(argv)
    init_db()
    with SessionLocal() as db:
        if a.cmd == "init":
            from .services import predictor
            predictor.register_artifacts(db)
            mv = predictor.active_version(db)
            print("database ready;", f"active model {mv.name}" if mv else "no model file found")
        elif a.cmd == "create-admin":
            pw = a.password or (os.environ.get(a.password_env, "") if a.password_env else "") or \
                getpass.getpass("Password (8+ characters, letters and digits): ")
            if len(pw) < 8 or pw.isalpha() or pw.isdigit():
                sys.exit("password must have at least 8 characters, with letters and digits")
            u = db.scalar(select(User).where(User.email == a.email.lower()))
            if u:
                u.role, u.is_active, u.password_hash = "admin", True, hash_password(pw)
            else:
                db.add(User(email=a.email.lower(), name=a.name, role="admin", password_hash=hash_password(pw)))
            db.commit(); print("admin ready:", a.email.lower())
        elif a.cmd == "create-project":
            cfg = {k: v for k, v in (("product", a.product), ("repo", a.repo)) if v}
            db.add(Project(key=a.key, name=a.name, tracker=a.tracker, source_config=cfg)); db.commit()
            print("project created:", a.key)
        elif a.cmd == "demo-data":
            demo = [("admin@demo.local", "Demo Admin", "admin"), ("triager@demo.local", "Demo Triager", "triager"),
                    ("reporter@demo.local", "Demo Reporter", "reporter")]
            for email, name, role in demo:
                if not db.scalar(select(User).where(User.email == email)):
                    db.add(User(email=email, name=name, role=role, password_hash=hash_password("demo1234")))
            if not db.scalar(select(Project).where(Project.key == "FIREFOX")):
                db.add(Project(key="FIREFOX", name="Mozilla Firefox", tracker="bugzilla", source_config={"product": "Firefox"}))
            db.commit()
            print("demo users (password demo1234): admin@demo.local, triager@demo.local, reporter@demo.local; project FIREFOX")
        elif a.cmd == "replay":
            from .services import predictor, replay
            predictor.register_artifacts(db)
            print(replay.replay(db, a.file, a.project, leave_open=a.leave_open, limit=a.limit))


if __name__ == "__main__":
    main()
