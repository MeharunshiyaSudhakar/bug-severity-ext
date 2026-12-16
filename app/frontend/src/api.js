// Small fetch wrapper: adds the token, turns errors into messages, signs out on 401.
const KEY = "triage.session";

export function session() {
  try { return JSON.parse(localStorage.getItem(KEY)) || null; } catch { return null; }
}
export function saveSession(s) {
  try { s ? localStorage.setItem(KEY, JSON.stringify(s)) : localStorage.removeItem(KEY); } catch { /* private mode */ }
  window.dispatchEvent(new Event("triage-session"));
}

export async function api(path, { method = "GET", body, form, params } = {}) {
  const s = session();
  const headers = {};
  if (s) headers.Authorization = `Bearer ${s.access_token}`;
  let url = path;
  if (params) {
    const q = new URLSearchParams(Object.entries(params).filter(([, v]) => v !== "" && v !== null && v !== undefined));
    if ([...q].length) url += "?" + q;
  }
  let payload;
  if (form) payload = form;
  else if (body !== undefined) { headers["Content-Type"] = "application/json"; payload = JSON.stringify(body); }
  const r = await fetch(url, { method, headers, body: payload });
  if (r.status === 401 && s) { saveSession(null); throw new Error("Your session ended. Please sign in again."); }
  const data = r.headers.get("content-type")?.includes("json") ? await r.json() : await r.text();
  if (!r.ok) {
    const d = data && data.detail;
    throw new Error(Array.isArray(d) ? d.map((x) => `${x.loc?.slice(-1)[0]}: ${x.msg}`).join("; ") : d || r.statusText);
  }
  return data;
}

export const LEVELS = ["low", "medium", "high"];
