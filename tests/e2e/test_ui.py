"""End-to-end UI tests: the real server and the built React app in a headless Chrome.

Skipped when Playwright or a Chrome/Chromium browser is not installed, or the front end is not built.
Run alone with:  python -m pytest tests/e2e -q"""
import os, shutil, socket, subprocess, sys, time, urllib.request
from pathlib import Path
import pytest

ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "app" / "backend"
pw = pytest.importorskip("playwright.sync_api")
CHROME = next((p for p in (os.environ.get("CHROME_PATH"), "/usr/bin/google-chrome", "/usr/bin/chromium", "/usr/bin/chromium-browser",
                           r"C:\Program Files\Google\Chrome\Application\chrome.exe") if p and Path(p).exists()), None)
if not (ROOT / "app" / "frontend" / "dist" / "index.html").exists():
    pytest.skip("front end not built (cd app/frontend && npm run build)", allow_module_level=True)


def _free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close(); return port


@pytest.fixture(scope="module")
def server(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("e2e")
    env = {**os.environ, "DATABASE_URL": f"sqlite:///{tmp / 'e2e.db'}", "TRIAGE_SECRET": "e2e-" + "s" * 40,
           "PYTHONPATH": str(BACKEND)}
    run = lambda *a: subprocess.run([sys.executable, "-m", "triage.cli", *a], cwd=BACKEND, env=env, check=True, capture_output=True)
    run("demo-data"); run("replay", "--limit", "400", "--leave-open", "20")
    port = _free_port()
    proc = subprocess.Popen([sys.executable, "-m", "uvicorn", "api:app", "--port", str(port)], cwd=BACKEND, env=env,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    url = f"http://127.0.0.1:{port}"
    for _ in range(60):
        try:
            urllib.request.urlopen(url + "/api/health", timeout=1); break
        except Exception:
            time.sleep(0.5)
    else:
        proc.kill(); pytest.fail("server did not start")
    yield url
    proc.terminate(); proc.wait(10)


@pytest.fixture(scope="module")
def browser():
    with pw.sync_playwright() as p:
        try:
            b = p.chromium.launch(executable_path=CHROME, args=["--no-sandbox"]) if CHROME else p.chromium.launch()
        except Exception as e:                                              # no browser installed
            pytest.skip(f"no Chrome/Chromium available: {e}")
        yield b
        b.close()


@pytest.fixture
def page(browser):
    ctx = browser.new_context(viewport={"width": 1280, "height": 900})
    pg = ctx.new_page(); errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    yield pg
    ctx.close()
    assert not errors, errors


def sign_in(pg, url, email, pw_="demo1234"):
    pg.goto(url); pg.fill("input[type=email]", email); pg.fill("input[type=password]", pw_)
    pg.click("button:has-text('Sign in')"); pg.wait_for_selector("nav")


def tabs(pg):
    return [t.strip() for t in pg.locator("nav button").all_inner_texts()]


def test_wrong_password_is_refused(page, server):
    page.goto(server); page.fill("input[type=email]", "triager@demo.local"); page.fill("input[type=password]", "nope1234")
    page.click("button:has-text('Sign in')")
    page.wait_for_selector(".error")
    assert "wrong e-mail or password" in page.inner_text(".error")


def test_reporter_submits_and_sees_prediction(page, server):
    sign_in(page, server, "reporter@demo.local")
    assert "Admin" not in tabs(page) and "Triage queue" not in tabs(page) and "My reports" not in tabs(page)
    page.fill("input[placeholder='Short summary of the problem']", "Browser crashes and loses all open tabs on startup")
    page.click("form button.primary")                                        # (the nav tab has the same text)
    page.wait_for_selector(".verdict .pill")
    assert page.inner_text(".verdict .pill").strip().lower() in ("low", "medium", "high")
    page.click("nav >> text=Reports"); page.wait_for_selector("table.clickable tbody tr")
    assert "Browser crashes" in page.inner_text("table.clickable")          # reporters see their own reports


def test_triager_queue_dashboard_drift(page, server):
    sign_in(page, server, "triager@demo.local")
    page.click("nav >> text=Triage queue"); page.wait_for_selector(".decide")
    waiting = lambda: int(page.inner_text("h2 >> nth=0").split("(")[1].split()[0].replace(",", ""))
    n0 = waiting()
    page.keyboard.press("a")                                                # accept the model's level
    page.wait_for_selector(f"h2:has-text('({n0 - 1} waiting')")         # (no wait_for_function: the CSP forbids eval)
    page.wait_for_selector(".decide"); page.keyboard.press("3")                          # set high
    page.wait_for_selector(f"h2:has-text('({n0 - 2} waiting')")
    page.click("nav >> text=Dashboard"); page.wait_for_selector(".tiles .big")
    assert "reports" in page.inner_text(".tiles")
    page.click("nav >> text=Drift monitor"); page.wait_for_selector("text=Live drift monitor")
    page.click("button:has-text('Research study')"); page.wait_for_selector("text=Static (never updated)")


def test_admin_models_settings_audit(page, server):
    sign_in(page, server, "admin@demo.local")
    page.click("nav >> text=Models"); page.wait_for_selector("text=Model versions")
    page.wait_for_selector("table tbody tr >> text=msr2013")              # rows load after the heading
    assert "msr2013" in page.inner_text("table") and "active" in page.inner_text("table")
    page.click("nav >> text=Admin"); page.click("button:has-text('Settings')"); page.wait_for_selector("code:has-text('drift_min_reports')")
    row = page.locator("tr", has=page.locator("code:has-text('drift_min_reports')"))
    row.locator("input").fill("25"); row.locator("button:has-text('Save')").click()
    page.wait_for_selector(".ok:has-text('drift_min_reports saved')")
    page.click("button:has-text('Audit log')"); page.wait_for_selector("code:has-text('setting_changed')")
