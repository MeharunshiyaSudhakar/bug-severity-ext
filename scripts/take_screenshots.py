"""Screenshots of every page for the user manual (docs/screens/*.png), taken from a fresh demo system.

  python scripts/take_screenshots.py [--chrome /usr/bin/google-chrome] [--skip-retrain]

Starts the server on a free port with its own temporary data folder, loads the demo users and the MSR 2013 history
replay, imports docs/samples/sample_reports.csv, runs one real retraining (so the Models page shows a genuine hold-out
check), then signs in as each role and captures the pages. Needs: pip install playwright, and Chrome or Chromium."""
from __future__ import annotations
import argparse, json, os, shutil, socket, subprocess, sys, tempfile, time, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "app" / "backend"
OUT = ROOT / "docs" / "screens"
PW = "demo1234"


def free_port() -> int:
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


def call(base, path, token=None, method="GET", body=None):
    req = urllib.request.Request(base + path, method=method, data=None if body is None else json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json", **({"Authorization": f"Bearer {token}"} if token else {})})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read() or b"null")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--chrome", default=shutil.which("google-chrome") or shutil.which("chromium") or "")
    ap.add_argument("--skip-retrain", action="store_true")
    ap.add_argument("--scale", type=float, default=1.25, help="device pixel ratio (2.6 for print-quality figures)")
    ap.add_argument("--out", default=str(OUT))
    a = ap.parse_args()
    out = Path(a.out)
    from playwright.sync_api import sync_playwright

    tmp = Path(tempfile.mkdtemp(prefix="triage-shots-"))
    art = tmp / "artifacts"; art.mkdir()
    for f in (BACKEND / "artifacts").iterdir():                      # shipped models only, not local retrains
        if not f.name.startswith("retrain-"):
            shutil.copy(f, art / f.name)
    env = {**os.environ, "TRIAGE_DATA_DIR": str(tmp), "TRIAGE_ARTIFACTS": str(art), "PYTHONUNBUFFERED": "1"}
    env.pop("DATABASE_URL", None)
    run = lambda *args: subprocess.run([sys.executable, "-m", "triage.cli", *args], cwd=BACKEND, env=env, check=True,
                                       capture_output=True, text=True)
    run("init"); run("demo-data"); print(run("replay").stdout.strip())
    port = free_port(); base = f"http://127.0.0.1:{port}"
    srv = subprocess.Popen([sys.executable, "-m", "uvicorn", "api:app", "--port", str(port)], cwd=BACKEND, env=env,
                           stdout=open(tmp / "server.log", "w"), stderr=subprocess.STDOUT)
    try:
        for _ in range(120):
            try:
                call(base, "/api/health"); break
            except Exception:
                time.sleep(0.5)
        admin = call(base, "/api/auth/login", method="POST", body={"email": "admin@demo.local", "password": PW})["access_token"]
        if not a.skip_retrain:
            t0 = time.time(); call(base, "/api/models/retrain", admin, "POST")
            while time.time() - t0 < 900:
                vs = call(base, "/api/models", admin)
                if not any(v["status"] == "training" for v in vs):
                    break
                time.sleep(5)
            print("retraining finished in", round(time.time() - t0), "s:", [(v["name"], v["status"], v.get("notes")) for v in vs][:2])

        out.mkdir(parents=True, exist_ok=True)
        with sync_playwright() as p:
            b = p.chromium.launch(executable_path=a.chrome or None, args=["--no-sandbox"])
            pg = b.new_page(viewport={"width": 1280, "height": 820}, device_scale_factor=a.scale)
            errors = []
            pg.on("pageerror", lambda e: errors.append(str(e)))

            def shot(name, full=False):
                pg.wait_for_timeout(900)
                pg.screenshot(path=str(out / f"{name}.png"), full_page=full)
                print("  ", name)

            def sign_in(email):
                pg.goto(base + "/"); pg.wait_for_selector("input[type=email]")
                pg.fill("input[type=email]", email); pg.fill("input[type=password]", PW)
                pg.click("button:has-text('Sign in')"); pg.wait_for_selector("nav")

            def tab(label):
                pg.click(f"nav >> text={label}"); pg.wait_for_timeout(700)

            def sign_out():
                pg.click("button:has-text('Sign out')"); pg.wait_for_selector("input[type=email]")

            for f in out.glob("*.png"):
                f.unlink()
            pg.goto(base + "/"); pg.wait_for_selector("input[type=email]"); shot("01_sign_in")

            # reporter
            sign_in("reporter@demo.local")
            pg.click("button:has-text('example 1')"); pg.click("form button.primary")
            pg.wait_for_selector(".verdict"); shot("02_reporter_submit", full=True)
            tab("Reports"); pg.click("table.clickable tbody tr >> nth=0"); pg.wait_for_selector(".verdict"); shot("03_reporter_my_reports")
            sign_out()

            # triager
            sign_in("triager@demo.local")
            tab("Import")
            pg.set_input_files("input[type=file]", str(ROOT / "docs" / "samples" / "sample_reports.csv"))
            pg.click("button:has-text('Upload and import')"); pg.wait_for_selector(".ok, .error"); shot("04_triager_import", full=True)
            tab("Triage queue"); pg.wait_for_selector(".decide"); shot("05_triager_queue")
            tab("Reports"); pg.select_option("select >> nth=3", "true")
            pg.wait_for_timeout(800); pg.click("table.clickable tbody tr >> nth=0"); pg.wait_for_selector(".verdict")
            shot("06_triager_reports_flagged")
            tab("Dashboard"); pg.wait_for_selector("text=Reports per"); shot("07_dashboard", full=True)
            tab("Drift monitor"); pg.wait_for_timeout(1500); shot("08_drift_live", full=True)
            pg.click("button:has-text('Research study')"); pg.wait_for_timeout(1500); shot("09_drift_study", full=True)
            tab("Reporter vs triager"); pg.wait_for_timeout(1200); shot("10_reporter_vs_triager", full=True)
            sign_out()

            # admin
            sign_in("admin@demo.local")
            tab("Models"); pg.wait_for_selector("table tbody tr")
            pg.click("table.clickable tbody tr >> nth=0"); pg.wait_for_timeout(1200); shot("11_models", full=True)
            tab("Admin"); pg.wait_for_selector("text=Users"); shot("12_admin_users")
            pg.click("button:has-text('Projects and data sources')"); shot("13_admin_projects")
            pg.click("button:has-text('Settings')"); shot("14_admin_settings", full=True)
            pg.click("button:has-text('Audit log')"); shot("15_admin_audit")
            pg.click(".who button.link >> nth=0"); pg.wait_for_selector("text=My account"); shot("16_account")
            pg.goto(base + "/docs"); pg.wait_for_selector("text=Severity Triage System"); shot("17_api_docs")
            b.close()
            if errors:
                print("page errors:", errors)
    finally:
        srv.terminate(); srv.wait(10)
        shutil.rmtree(tmp, ignore_errors=True)
    print("screenshots in", out)


if __name__ == "__main__":
    main()
