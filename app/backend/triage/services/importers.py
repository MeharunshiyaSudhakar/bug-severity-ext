"""Turn external sources into report rows: CSV files, Bugzilla (REST) and GitHub Issues (REST).

Every importer returns a list of dicts with: external_id, title, description, component, reporter_severity, filed_at.
Network access goes through `fetch(url, headers) -> (status, json)` so tests can replace it."""
from __future__ import annotations
import csv, io, json, re, time, urllib.error, urllib.parse, urllib.request
from datetime import date, datetime, timezone

UA = "severity-triage-system/1.0 (Kongu Engineering College student project)"
SEVERITY_WORDS = {"blocker", "critical", "major", "normal", "minor", "trivial", "s1", "s2", "s3", "s4"}


def http_fetch(url: str, headers: dict | None = None, retries: int = 3):
    h = {"User-Agent": UA, "Accept": "application/json", **(headers or {})}
    for k in range(retries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=60) as r:
                return r.status, json.loads(r.read().decode("utf-8", "replace"))
        except urllib.error.HTTPError as e:
            if 400 <= e.code < 500 and e.code != 429:
                try:
                    return e.code, json.loads(e.read().decode("utf-8", "replace"))
                except Exception:
                    return e.code, {}
        except Exception:
            pass
        time.sleep(1.5 * (k + 1))
    return 0, {}


def parse_time(v) -> datetime:
    if not v:
        return datetime.now(timezone.utc)
    try:
        d = datetime.fromisoformat(str(v).replace("Z", "+00:00"))
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except ValueError:
        return datetime.now(timezone.utc)


# ---------------------------------------------------------------- CSV
CSV_ALIASES = {"title": ("title", "summary", "short_desc"), "description": ("description", "body", "text"),
               "component": ("component",), "reporter_severity": ("reporter_severity", "severity", "bug_severity", "severity_raw"),
               "external_id": ("external_id", "id", "bug_id", "report_id"), "filed_at": ("filed_at", "created_at", "creation_time")}


def from_csv(data: bytes, max_rows: int = 50000) -> list[dict]:
    text = data.decode("utf-8-sig", errors="replace")
    reader = csv.DictReader(io.StringIO(text))
    cols = {c.strip().lower(): c for c in (reader.fieldnames or [])}
    pick = {k: next((cols[a] for a in al if a in cols), None) for k, al in CSV_ALIASES.items()}
    if pick["title"] is None:
        raise ValueError(f"the CSV needs a 'title' (or 'summary') column; it has {list(cols)}")
    out = []
    for i, row in enumerate(reader):
        if i >= max_rows:
            break
        get = lambda k: (row.get(pick[k]) or "").strip() if pick[k] else ""
        if len(get("title")) < 3:
            continue
        out.append({"external_id": get("external_id") or None, "title": get("title")[:500],
                    "description": get("description")[:20000], "component": get("component")[:200],
                    "reporter_severity": get("reporter_severity").lower()[:40], "filed_at": parse_time(get("filed_at"))})
    return out


# ---------------------------------------------------------------- Bugzilla
def from_bugzilla(base: str, product: str, since: date, until: date | None = None, component: str | None = None,
                  limit: int = 200, defects_only: bool = True, fetch=http_fetch) -> list[dict]:
    q = [("product", product), ("creation_time", since.isoformat()), ("limit", str(limit)), ("order", "bug_id"),
         ("include_fields", "id,summary,component,severity,creation_time,type")]
    if component:
        q.append(("component", component))
    if defects_only:
        q.append(("type", "defect"))
    status, js = fetch(f"{base.rstrip('/')}/rest/bug?" + urllib.parse.urlencode(q))
    if status != 200 or "bugs" not in js:
        raise RuntimeError(f"Bugzilla search failed (HTTP {status}): {js.get('message', '') if isinstance(js, dict) else ''}")
    bugs = [b for b in js["bugs"] if until is None or parse_time(b.get("creation_time")).date() <= until]
    desc = {}
    ids = [b["id"] for b in bugs]
    for s in range(0, len(ids), 50):                      # comment 0 is the description
        chunk = ids[s:s + 50]
        url = f"{base.rstrip('/')}/rest/bug/{chunk[0]}/comment?" + urllib.parse.urlencode([("ids", i) for i in chunk[1:]])
        st, cj = fetch(url)
        if st == 200:
            for bid, v in cj.get("bugs", {}).items():
                cs = v.get("comments", [])
                c0 = [c for c in cs if c.get("count") == 0] or cs[:1]
                if c0:
                    desc[int(bid)] = c0[0].get("text", "")
    sev = lambda s: "" if str(s).strip() in ("--", "n/a", "") else str(s).strip().lower()
    return [{"external_id": str(b["id"]), "title": (b.get("summary") or "")[:500], "description": desc.get(b["id"], "")[:20000],
             "component": (b.get("component") or "")[:200], "reporter_severity": sev(b.get("severity", "")),
             "filed_at": parse_time(b.get("creation_time"))} for b in bugs if len(b.get("summary") or "") >= 3]


# ---------------------------------------------------------------- GitHub Issues
def severity_from_labels(labels: list) -> str:
    """'severity: high', 'S2', 'critical', 'priority/blocker' ... -> raw severity value, or '' if none."""
    for lab in labels:
        name = (lab.get("name") if isinstance(lab, dict) else str(lab)).strip().lower()
        m = re.match(r"^(severity|sev|priority)\s*[:/=-]?\s*(\w+)$", name)
        word = m.group(2) if m else name
        if word in SEVERITY_WORDS:
            return word
        if word in ("high", "medium", "low"):
            return {"high": "major", "medium": "normal", "low": "minor"}[word]
    return ""


def from_github(api: str, repo: str, since: date | None = None, state: str = "all", limit: int = 200,
                token: str | None = None, fetch=http_fetch) -> list[dict]:
    headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    out, page = [], 1
    while len(out) < limit:
        q = {"state": state, "per_page": "100", "page": str(page), "sort": "created", "direction": "asc"}
        if since:
            q["since"] = since.isoformat() + "T00:00:00Z"
        status, js = fetch(f"{api.rstrip('/')}/repos/{repo}/issues?" + urllib.parse.urlencode(q), headers)
        if status != 200 or not isinstance(js, list):
            msg = js.get("message", "") if isinstance(js, dict) else ""
            raise RuntimeError(f"GitHub request failed (HTTP {status}) {msg}".strip())
        if not js:
            break
        for it in js:
            if "pull_request" in it:
                continue                                    # the issues API also lists pull requests
            labels = it.get("labels", [])
            comp = next((l["name"].split(":", 1)[1].strip() for l in labels if isinstance(l, dict)
                         and l.get("name", "").lower().startswith(("component:", "area:"))), "")
            out.append({"external_id": str(it["number"]), "title": (it.get("title") or "")[:500],
                        "description": (it.get("body") or "")[:20000], "component": comp[:200],
                        "reporter_severity": severity_from_labels(labels), "filed_at": parse_time(it.get("created_at"))})
            if len(out) >= limit:
                break
        page += 1
    return [r for r in out if len(r["title"]) >= 3]
