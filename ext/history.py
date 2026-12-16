"""Fetch and parse the change history of Mozilla bugs from the public bugzilla.mozilla.org REST API.

Request: GET /rest/bug/<first>/history?ids=<id>&ids=<id>...  (public data, read without login).
Only changes to the fields in KEEP_FIELDS are kept. The person who made a change ("who") is NOT stored:
it is an e-mail address and the study does not need it.
A batch that errors (for example, a bug that has since become private) is split in half recursively.
"""
from __future__ import annotations
import json, time, urllib.error, urllib.parse, urllib.request

API = "https://bugzilla.mozilla.org/rest/bug/{first}/history?"
UA = "severity-ext-research/1.0 (academic study of bug severity labels; public read-only)"
# Bugzilla's REST API names the severity field "severity"; older installations use "bug_severity".
KEEP_FIELDS = {"severity", "bug_severity", "priority", "component", "product", "type", "bug_type"}
FIELD_ALIASES = {"bug_severity": "severity", "bug_type": "type"}


def get_json(url: str, retries: int = 5, pause: float = 1.0) -> dict:
    for k in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=120) as r:
                return json.loads(r.read().decode("utf-8", "replace"))
        except urllib.error.HTTPError as e:            # 4xx other than 429: do not retry
            if 400 <= e.code < 500 and e.code != 429:
                return {"error": True, "code": e.code}
            time.sleep(pause * (2 ** k))
        except Exception:
            time.sleep(pause * (2 ** k))
    return {"error": True, "code": "retries"}


def parse_bug(bug: dict) -> list[dict]:
    """One row per kept field change: bug_id, when, field, removed, added (no 'who')."""
    rows = []
    bid = int(bug["id"])
    for h in bug.get("history", []):
        for c in h.get("changes", []):
            f = c.get("field_name", "")
            if f in KEEP_FIELDS:
                rows.append({"bug_id": bid, "when": h.get("when", ""), "field": FIELD_ALIASES.get(f, f),
                             "removed": c.get("removed", ""), "added": c.get("added", "")})
    return rows


def fetch_batch(ids: list[int], fetch=get_json) -> tuple[dict[int, list[dict]], list[int]]:
    """Return ({bug_id: rows}, failed_ids). A bug with no kept changes maps to an empty list."""
    url = API.format(first=ids[0]) + urllib.parse.urlencode([("ids", i) for i in ids[1:]])
    js = fetch(url)
    if js.get("error") or "bugs" not in js:
        if len(ids) == 1:
            return {}, list(ids)
        h = len(ids) // 2
        a, fa = fetch_batch(ids[:h], fetch)
        b, fb = fetch_batch(ids[h:], fetch)
        a.update(b)
        return a, fa + fb
    out = {int(b["id"]): parse_bug(b) for b in js["bugs"]}
    missing = [i for i in ids if i not in out]
    return out, missing
