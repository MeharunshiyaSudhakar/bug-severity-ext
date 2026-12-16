import React, { useEffect, useState } from "react";
import { api, saveSession, session } from "./api.js";
import Login from "./Login.jsx";
import Triage from "./Triage.jsx";
import Reports from "./Reports.jsx";
import Import from "./Import.jsx";
import Admin from "./Admin.jsx";
import Drift from "./Drift.jsx";
import Labels from "./Labels.jsx";
import Queue from "./Queue.jsx";
import Models from "./Models.jsx";
import Dashboard from "./Dashboard.jsx";
import Account from "./Account.jsx";

const TABS = [
  ["submit", "Submit report", ["reporter", "triager", "admin"]],
  ["queue", "Triage queue", ["triager", "admin"]],
  ["dashboard", "Dashboard", ["triager", "admin"]],
  ["reports", "Reports", ["reporter", "triager", "admin"]],
  ["import", "Import", ["triager", "admin"]],
  ["models", "Models", ["triager", "admin"]],
  ["drift", "Drift monitor", ["triager", "admin"]],
  ["labels", "Reporter vs triager", ["triager", "admin"]],
  ["admin", "Admin", ["admin"]],
];

export default function App() {
  const [s, setS] = useState(session());
  const [tab, setTab] = useState("submit");
  const [projects, setProjects] = useState([]);
  const [model, setModel] = useState(null);
  useEffect(() => { const f = () => setS(session()); window.addEventListener("triage-session", f); return () => window.removeEventListener("triage-session", f); }, []);
  const reloadProjects = () => api("/api/projects").then(setProjects).catch(() => {});
  useEffect(() => { if (s) { reloadProjects(); api("/api/model").then(setModel).catch(() => setModel(null)); } }, [s]);
  if (!s) return <Login />;
  const user = s.user;
  const tabs = TABS.filter(([, , roles]) => roles.includes(user.role));
  return (
    <div className="page">
      <header className="top">
        <div>
          <h1>Severity Triage System</h1>
          <p className="sub">{model ? <>model <b>{model.name}</b>{model.test ? <> · test Macro-F1 {Number(model.test.macro_f1).toFixed(3)}</> : null}</> : "no model loaded"}</p>
        </div>
        <div className="who"><button className="link" onClick={() => setTab("account")}>{user.name}</button><span>· <b>{user.role}</b></span><button className="link" onClick={() => saveSession(null)}>Sign out</button></div>
      </header>
      <nav>{tabs.map(([k, label]) => <button key={k} className={tab === k ? "tab on" : "tab"} onClick={() => setTab(k)}>{label}</button>)}</nav>
      <main>
        {tab === "submit" && <Triage projects={projects} />}
        {tab === "queue" && <Queue projects={projects} />}
        {tab === "dashboard" && <Dashboard projects={projects} />}
        {tab === "reports" && <Reports projects={projects} user={user} />}
        {tab === "import" && <Import projects={projects} onDone={reloadProjects} />}
        {tab === "models" && <Models me={user} onChange={() => api("/api/model").then(setModel).catch(() => setModel(null))} />}
        {tab === "drift" && <Drift />}
        {tab === "labels" && <Labels />}
        {tab === "account" && <Account user={user} />}
        {tab === "admin" && <Admin projects={projects} reloadProjects={reloadProjects} me={user} />}
      </main>
      <footer>Kongu Engineering College · Department of Computer Science and Design · 8th-semester project</footer>
    </div>
  );
}
