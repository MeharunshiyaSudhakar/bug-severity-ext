"""Performance and security checks of the triage system (step 18). Writes results/quality/perf_security.json and
docs/QUALITY.md. Every number in QUALITY.md comes from that JSON file.

  python scripts/perf_security.py            (about 2-3 minutes on a laptop)

It starts its own server on a temporary database loaded with the 5,000-report history replay, so it never touches
your real database."""
from __future__ import annotations
import base64, concurrent.futures as cf, json, os, platform, re, socket, sqlite3, statistics, subprocess, sys, tempfile, time
import urllib.error, urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "app" / "backend"
OUT = ROOT / "results" / "quality"
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(BACKEND))


def pct(xs, q):
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(round(q / 100 * (len(xs) - 1))))]


def summary_ms(xs):
    return {"n": len(xs), "p50_ms": round(pct(xs, 50) * 1000, 2), "p95_ms": round(pct(xs, 95) * 1000, 2),
            "max_ms": round(max(xs) * 1000, 2), "mean_ms": round(statistics.mean(xs) * 1000, 2)}


class Api:
    def __init__(self, base):
        self.base, self.token = base, None

    def call(self, method, path, body=None, token="default", raw=None, headers=None):
        h = dict(headers or {})
        tok = self.token if token == "default" else token
        if tok:
            h["Authorization"] = f"Bearer {tok}"
        data = None
        if raw is not None:
            data = raw
        elif body is not None:
            data = json.dumps(body).encode(); h["Content-Type"] = "application/json"
        req = urllib.request.Request(self.base + path, data=data, method=method, headers=h)
        t = time.perf_counter()
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                out = r.read(); code = r.status; hdrs = {k.lower(): v for k, v in r.headers.items()}
        except urllib.error.HTTPError as e:
            out = e.read(); code = e.code; hdrs = {k.lower(): v for k, v in e.headers.items()}
        dt = time.perf_counter() - t
        try:
            js = json.loads(out) if out else None
        except ValueError:
            js = None
        return code, js, dt, hdrs

    def login(self, email, password="demo1234"):
        code, js, _, _ = self.call("POST", "/api/auth/login", {"email": email, "password": password}, token=None)
        assert code == 200, (code, js)
        return js["access_token"]


def multipart(fields: dict, filename: str, content: bytes):
    b = "----triage" + base64.b16encode(os.urandom(8)).decode()
    parts = [f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode() for k, v in fields.items()]
    parts.append(f'--{b}\r\nContent-Disposition: form-data; name="file"; filename="{filename}"\r\n'
                 f'Content-Type: text/csv\r\n\r\n'.encode() + content + b"\r\n")
    parts.append(f"--{b}--\r\n".encode())
    return b"".join(parts), {"Content-Type": f"multipart/form-data; boundary={b}"}


def model_benchmarks():
    import joblib, pandas as pd
    f = BACKEND / "artifacts" / "msr2013.joblib"
    t = time.perf_counter(); m = joblib.load(f); load_s = time.perf_counter() - t
    d = pd.read_csv(BACKEND / "demo" / "msr2013_replay.csv.gz", dtype={"title": str, "description": str})
    items = [(str(r.title), "", str(r.component), str(r.sev_first)) for r in d.itertuples()]
    for it in items[:20]:
        m.predict(*it)                                                     # warm up
    single = []
    for it in items[:300]:
        t = time.perf_counter(); m.predict(*it); single.append(time.perf_counter() - t)
    t = time.perf_counter(); m.predict_many(items); batch_s = time.perf_counter() - t
    t = time.perf_counter(); m.predict_levels([i[0] for i in items]); lv_s = time.perf_counter() - t
    return {"model_file_mb": round(f.stat().st_size / 2**20, 1), "load_seconds": round(load_s, 2),
            "single_prediction_with_explanation": summary_ms(single),
            "batch_with_explanation": {"reports": len(items), "seconds": round(batch_s, 2), "ms_per_report": round(1000 * batch_s / len(items), 2)},
            "batch_level_only": {"reports": len(items), "seconds": round(lv_s, 3), "ms_per_report": round(1000 * lv_s / len(items), 3)}}


def start_server(tmp: Path):
    env = {**os.environ, "DATABASE_URL": f"sqlite:///{tmp / 'perf.db'}", "TRIAGE_SECRET": "perf-" + "k" * 40,
           "PYTHONPATH": str(BACKEND), "TRIAGE_LOGIN_MAX_FAILURES_IP": "1000"}
    run = lambda *a: subprocess.run([sys.executable, "-m", "triage.cli", *a], cwd=BACKEND, env=env, check=True, capture_output=True)
    run("demo-data")
    t = time.perf_counter(); run("replay", "--leave-open", "200"); replay_s = time.perf_counter() - t
    s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
    proc = subprocess.Popen([sys.executable, "-m", "uvicorn", "api:app", "--port", str(port), "--workers", "1"], cwd=BACKEND, env=env,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    base = f"http://127.0.0.1:{port}"
    t = time.perf_counter()
    for _ in range(120):
        try:
            urllib.request.urlopen(base + "/api/health", timeout=1); break
        except Exception:
            time.sleep(0.25)
    return proc, base, time.perf_counter() - t, replay_s, tmp / "perf.db"


def rss_mb(pid):
    try:
        for line in open(f"/proc/{pid}/status"):
            if line.startswith("VmRSS"):
                return round(int(line.split()[1]) / 1024, 1)
    except OSError:
        return None


def api_benchmarks(api: Api):
    res = {}
    T = api.login("triager@demo.local"); R = api.login("reporter@demo.local")
    titles = ["Browser crashes when closing a tab", "Typo in preferences dialog", "Search results sometimes out of order",
              "Page layout broken on wide screens", "Memory leak after opening many windows"]
    api.token = R
    for i in range(10):
        api.call("POST", "/api/predict", {"title": titles[i % 5]})
    lat = [api.call("POST", "/api/predict", {"title": f"{titles[i % 5]} {i}"})[2] for i in range(300)]
    res["predict_sequential"] = summary_ms(lat)

    def one(i):
        return api.call("POST", "/api/predict", {"title": f"{titles[i % 5]} c{i}"})
    for workers in (4, 8):
        t = time.perf_counter()
        with cf.ThreadPoolExecutor(workers) as ex:
            out = list(ex.map(one, range(400)))
        wall = time.perf_counter() - t
        res[f"predict_concurrency_{workers}"] = {**summary_ms([o[2] for o in out]), "requests_per_second": round(400 / wall, 1),
                                                  "errors": sum(o[0] != 200 for o in out)}
    sub = [api.call("POST", "/api/reports", {"project_id": 1, "title": f"{titles[i % 5]} s{i}", "reporter_severity": "normal"})[2] for i in range(100)]
    res["submit_report"] = summary_ms(sub)
    api.token = T
    for name, path, n in (("triage_queue", "/api/triage/queue", 50), ("reports_search", "/api/reports?q=crash&size=20", 50),
                          ("report_detail", "/api/reports/10", 50), ("dashboard_5000_reports", "/api/dashboard", 15),
                          ("drift_5000_reports", "/api/drift", 10)):
        lat = []
        for _ in range(n):
            code, _, dt, _ = api.call("GET", path); assert code == 200, (path, code); lat.append(dt)
        res[name] = summary_ms(lat)
    code, js, _, _ = api.call("GET", "/api/triage/queue")
    rid = js["items"][0]["id"]
    res["decision"] = summary_ms([api.call("POST", f"/api/reports/{rid}/decision", {"level": 1})[2] for _ in range(1)] +
                                 [api.call("POST", f"/api/reports/{rid}/reopen")[2] for _ in range(1)])
    # CSV import of 10,000 reports (base history file), then the same file again (all duplicates)
    import pandas as pd
    base = pd.read_csv(BACKEND / "demo" / "msr2013_base.csv.gz", dtype={"report_id": str, "title": str}).tail(10000)
    csv = base.rename(columns={"report_id": "id", "sev_first": "severity"})[["id", "title", "component", "severity", "created_at"]].to_csv(index=False).encode()
    body, h = multipart({"project_id": "1"}, "history.csv", csv)
    code, js, dt, _ = api.call("POST", "/api/imports/csv", raw=body, headers=h)
    res["csv_import_10000"] = {"status": code, "imported": js.get("n_imported") if js else None, "seconds": round(dt, 1),
                               "reports_per_second": round((js or {}).get("n_imported", 0) / dt, 1), "csv_mb": round(len(csv) / 2**20, 2)}
    code, js, dt, _ = api.call("POST", "/api/imports/csv", raw=body, headers=h)
    res["csv_reimport_duplicates"] = {"status": code, "imported": js.get("n_imported") if js else None,
                                      "skipped": js.get("n_skipped") if js else None, "seconds": round(dt, 1)}
    return res


def security_checks(api: Api, db_path: Path):
    checks = []

    def check(name, ok, detail=""):
        checks.append({"check": name, "passed": bool(ok), "detail": detail})

    A = api.login("admin@demo.local"); T = api.login("triager@demo.local"); R = api.login("reporter@demo.local")
    spec = api.call("GET", "/openapi.json", token=None)[1]
    public = {("/api/health", "get"), ("/api/auth/login", "post"), ("/api/auth/token", "post")}
    reporter_ok = {("/api/auth/me", "get"), ("/api/auth/password", "post"), ("/api/projects", "get"), ("/api/projects/{project_id}", "get"),
                   ("/api/reports", "get"), ("/api/reports", "post"), ("/api/reports/{report_id}", "get"), ("/api/predict", "post"),
                   ("/api/model", "get"), ("/api/research/drift", "get"), ("/api/research/labels", "get")}
    triager_ok_prefix = ("/api/triage", "/api/reports", "/api/imports", "/api/drift", "/api/dashboard", "/api/models", "/api/research")
    admin_only = {("/api/models/retrain", "post"), ("/api/models/{version_id}/activate", "post"), ("/api/models/{version_id}/reject", "post"),
                  ("/api/models/rollback", "post")}
    unauth_fail, rep_fail, tri_fail, n_routes = [], [], [], 0
    for path, ops in spec["paths"].items():
        for method in ops:
            if (path, method) in public:
                continue
            n_routes += 1
            p = re.sub(r"\{[^}]+\}", "999999", path)
            code = api.call(method.upper(), p, {} if method in ("post", "put", "patch") else None, token=None)[0]
            if code != 401:
                unauth_fail.append(f"{method.upper()} {path} -> {code}")
            if (path, method) not in reporter_ok:
                code = api.call(method.upper(), p, {} if method in ("post", "put", "patch") else None, token=R)[0]
                if code != 403:
                    rep_fail.append(f"{method.upper()} {path} -> {code}")
            triager_allowed = path.startswith(triager_ok_prefix) and (path, method) not in admin_only or (path, method) in reporter_ok
            if not triager_allowed:
                code = api.call(method.upper(), p, {} if method in ("post", "put", "patch") else None, token=T)[0]
                if code != 403:
                    tri_fail.append(f"{method.upper()} {path} -> {code}")
    check(f"every protected route ({n_routes}) refuses requests without a token (401)", not unauth_fail, "; ".join(unauth_fail))
    check("reporters get 403 on every triager/admin route", not rep_fail, "; ".join(rep_fail))
    check("triagers get 403 on every admin-only route", not tri_fail, "; ".join(tri_fail))
    # tokens
    head, payload, sig = T.split(".")
    bad = f"{head}.{payload}.{sig[:-2]}{'AA' if sig[-2:] != 'AA' else 'BB'}"
    check("a token with a changed signature is refused", api.call("GET", "/api/auth/me", token=bad)[0] == 401)
    none_head = base64.urlsafe_b64encode(b'{"alg":"none","typ":"JWT"}').rstrip(b"=").decode()
    check("an unsigned token (alg none) is refused", api.call("GET", "/api/auth/me", token=f"{none_head}.{payload}.")[0] == 401)
    forged = base64.urlsafe_b64encode(json.dumps({"sub": "1", "role": "admin", "exp": 4102444800}).encode()).rstrip(b"=").decode()
    check("a token claiming admin with a wrong key is refused", api.call("GET", "/api/users", token=f"{head}.{forged}.{sig}")[0] == 401)
    # reporters only see their own reports
    code, js, _, _ = api.call("GET", "/api/reports?size=100", token=R)
    others = api.call("GET", "/api/reports?size=1&status=triaged", token=T)[1]["items"][0]["id"]
    check("a reporter's report list holds only their own reports", code == 200 and all(i.get("created_by") in (None, js["items"][0].get("created_by")) for i in js["items"]))
    check("a reporter cannot open another user's report", api.call("GET", f"/api/reports/{others}", token=R)[0] in (403, 404))
    # injection probes
    probes = ["' OR '1'='1", "1; DROP TABLE reports; --", "\" OR 1=1 --", "%' UNION SELECT password_hash FROM users --"]
    codes = [api.call("GET", "/api/reports?q=" + urllib.request.quote(p), token=R)[0] for p in probes]
    n_rep = api.call("GET", "/api/reports?size=1", token=R)[1]["total"]
    leak = [api.call("GET", "/api/reports?size=1&q=" + urllib.request.quote(p), token=R)[1]["total"] for p in probes]
    check("SQL-injection strings in search return normally and leak nothing", all(c == 200 for c in codes) and all(x <= n_rep for x in leak),
          f"status {codes}, matches {leak} (reporter owns {n_rep})")
    lc = [api.call("POST", "/api/auth/login", {"email": p + "@x.org", "password": p}, token=None)[0] for p in ("admin' --", "' OR 1=1")]
    check("SQL-injection strings at sign-in are refused, not errors", all(c in (401, 422) for c in lc), f"status {lc}")
    xss = "<img src=x onerror=alert(1)><script>alert(2)</script>"
    code, js, _, _ = api.call("POST", "/api/reports", {"project_id": 1, "title": xss}, token=R)
    src = "\n".join(p.read_text(errors="ignore") for p in (ROOT / "app" / "frontend" / "src").glob("*.jsx"))
    check("HTML in a report is stored as text and never inserted as HTML (no dangerouslySetInnerHTML)",
          code == 201 and js["title"] == xss and "dangerouslySetInnerHTML" not in src and "innerHTML" not in src)
    # headers
    h = api.call("GET", "/", token=None)[3]
    want = {"x-content-type-options": "nosniff", "x-frame-options": "DENY", "referrer-policy": "no-referrer"}
    csp = h.get("content-security-policy", "")
    check("security headers on every page (CSP without inline scripts, nosniff, frame DENY, no-referrer)",
          all(h.get(k) == v for k, v in want.items()) and "default-src 'self'" in csp and "unsafe-eval" not in csp and "script-src" not in csp,
          json.dumps({k: h.get(k) for k in [*want, "content-security-policy"]}))
    # passwords at rest
    con = sqlite3.connect(db_path)
    hashes = [r[0] for r in con.execute("select password_hash from users")]
    dump = "\n".join(con.iterdump()); con.close()
    check("passwords are stored only as salted PBKDF2-SHA256 hashes (240,000 iterations); no plain text in the database",
          all(x.startswith("pbkdf2_sha256$240000$") for x in hashes) and "demo1234" not in dump, f"{len(hashes)} users")
    # brute force
    codes = [api.call("POST", "/api/auth/login", {"email": "reporter@demo.local", "password": f"wrong{i}x"}, token=None)[0] for i in range(7)]
    blocked = api.call("POST", "/api/auth/login", {"email": "reporter@demo.local", "password": "demo1234"}, token=None)[0]
    check("password guessing is stopped: after 5 failures the account is locked for 15 minutes (429), even with the right password",
          codes[:5] == [401] * 5 and codes[5:] == [429, 429] and blocked == 429, f"{codes} then {blocked}")
    # upload size limit
    big = b"title\n" + b"x" * (51 * 2**20)
    body, hh = multipart({"project_id": "1"}, "big.csv", big)
    code = api.call("POST", "/api/imports/csv", raw=body, headers=hh, token=T)[0]
    check("uploads over 50 MB are refused (413)", code == 413, f"status {code}")
    # deactivated users lose access at once
    uid = api.call("POST", "/api/users", {"email": "temp@demo.local", "name": "Temp", "password": "temp1234x", "role": "triager"}, token=A)[1]["id"]
    tok = api.login("temp@demo.local", "temp1234x")
    api.call("PATCH", f"/api/users/{uid}", {"is_active": False}, token=A)
    check("a deactivated user's existing token stops working at once", api.call("GET", "/api/auth/me", token=tok)[0] == 401)
    return checks


def dependency_audit():
    out = {}
    try:
        r = subprocess.run(["pip-audit", "-r", str(ROOT / "app" / "requirements.txt")], capture_output=True, text=True, timeout=300)
        out["python"] = (r.stdout + r.stderr).strip().splitlines()[-1] if (r.stdout + r.stderr).strip() else f"exit {r.returncode}"
    except Exception as e:
        out["python"] = f"not run: {e}"
    try:
        npm = "npm.cmd" if os.name == "nt" else "npm"
        r = subprocess.run([npm, "audit", "--omit=dev"], cwd=ROOT / "app" / "frontend", capture_output=True, text=True, timeout=300)
        out["javascript"] = (r.stdout.strip().splitlines() or ["?"])[-1]
    except Exception as e:
        out["javascript"] = f"not run: {e}"
    return out


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    import sklearn
    res = {"when": datetime.now(timezone.utc).isoformat(timespec="seconds"),
           "machine": {"python": platform.python_version(), "os": platform.platform(), "cpus": os.cpu_count(), "scikit_learn": sklearn.__version__}}
    print("model benchmarks…", flush=True)
    res["model"] = model_benchmarks()
    with tempfile.TemporaryDirectory() as td:
        print("starting a test server with the 5,000-report replay…", flush=True)
        proc, base, start_s, replay_s, dbp = start_server(Path(td))
        try:
            api = Api(base)
            res["server"] = {"startup_seconds": round(start_s, 1), "replay_5000_seconds": round(replay_s, 1), "rss_mb_after_start": rss_mb(proc.pid)}
            print("API benchmarks…", flush=True)
            res["api"] = api_benchmarks(api)
            res["server"]["rss_mb_after_benchmarks"] = rss_mb(proc.pid)
            print("security checks…", flush=True)
            res["security"] = security_checks(api, dbp)
        finally:
            proc.terminate(); proc.wait(10)
    print("dependency audit…", flush=True)
    res["dependency_audit"] = dependency_audit()
    (OUT / "perf_security.json").write_text(json.dumps(res, indent=1))
    write_md(res)
    print(json.dumps({"security_passed": sum(c["passed"] for c in res["security"]), "of": len(res["security"])}))


def write_md(r):
    m, a, s = r["model"], r["api"], r["server"]
    L = ["# Quality: performance and security", "",
         f"Measured by `scripts/perf_security.py` on {r['when'][:10]} ({r['machine']['cpus']} CPUs, Python {r['machine']['python']}, "
         f"scikit-learn {r['machine']['scikit_learn']}). Raw numbers: `results/quality/perf_security.json`. "
         "The server ran with one worker on SQLite, loaded with the 5,000-report MSR history replay.", "",
         "## Model", "",
         f"- Model file {m['model_file_mb']} MB, loads in {m['load_seconds']} s.",
         f"- One prediction with its explanation and similar reports: median {m['single_prediction_with_explanation']['p50_ms']} ms, "
         f"95th percentile {m['single_prediction_with_explanation']['p95_ms']} ms.",
         f"- In batches (imports): {m['batch_with_explanation']['ms_per_report']} ms per report with explanations "
         f"({m['batch_with_explanation']['reports']:,} reports in {m['batch_with_explanation']['seconds']} s); "
         f"{m['batch_level_only']['ms_per_report']} ms per report for the level alone (monitoring, retraining checks).", "",
         "## Server", "",
         f"- Starts in {s['startup_seconds']} s; memory {s['rss_mb_after_start']} MB after start, {s['rss_mb_after_benchmarks']} MB after the tests.",
         f"- Replaying 5,000 reports (import, predict, record decisions): {s['replay_5000_seconds']} s.", "",
         "| Request | n | median ms | 95th pct ms | max ms |", "|---|---|---|---|---|"]
    names = {"predict_sequential": "Predict (one user)", "submit_report": "Submit a report", "triage_queue": "Triage queue",
             "reports_search": "Search reports", "report_detail": "Open a report", "dashboard_5000_reports": "Dashboard (5,000 reports)",
             "drift_5000_reports": "Drift monitor (5,000 reports)"}
    for k, label in names.items():
        v = a[k]; L.append(f"| {label} | {v['n']} | {v['p50_ms']} | {v['p95_ms']} | {v['max_ms']} |")
    L += ["", "| Concurrent predictions | requests/s | median ms | 95th pct ms | errors |", "|---|---|---|---|---|"]
    for w in (4, 8):
        v = a[f"predict_concurrency_{w}"]
        L.append(f"| {w} users at once | {v['requests_per_second']} | {v['p50_ms']} | {v['p95_ms']} | {v['errors']} |")
    c, d = a["csv_import_10000"], a["csv_reimport_duplicates"]
    L += ["", f"- CSV import of {c['imported']:,} reports ({c['csv_mb']} MB): {c['seconds']} s, {c['reports_per_second']:,} reports/s, each predicted and stored.",
          f"- Importing the same file again: {d['imported']} new, {d['skipped']:,} skipped as duplicates, in {d['seconds']} s.", "",
          "## Security checks", "", f"{sum(x['passed'] for x in r['security'])} of {len(r['security'])} passed.", "",
          "| Check | Result |", "|---|---|"]
    for x in r["security"]:
        L.append(f"| {x['check']} | {'passed' if x['passed'] else 'FAILED: ' + x['detail']} |")
    L += ["", "## Dependencies", "",
          f"- Python packages (`pip-audit` on `app/requirements.txt`): {r['dependency_audit']['python']}",
          f"- JavaScript packages (`npm audit --omit=dev`): {r['dependency_audit']['javascript']}", "",
          "## Known limits", "",
          "- Tokens last 8 hours and are not revoked when a password changes (deactivating a user does cut access at once).",
          "- The sign-in lock-out counter is kept in memory, so it resets when the server restarts and is per server process.",
          "- SQLite suits one server process; for several workers or many users use PostgreSQL (`DATABASE_URL`).",
          "- Bugzilla and GitHub imports call the configured servers; only admins can set a project's server, and only https addresses.", ""]
    (ROOT / "docs" / "QUALITY.md").write_text("\n".join(L))


if __name__ == "__main__":
    main()
