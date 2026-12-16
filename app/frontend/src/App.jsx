import React, { useEffect, useState } from "react";
import Triage from "./Triage.jsx";
import Drift from "./Drift.jsx";
import Labels from "./Labels.jsx";

const TABS = [
  ["triage", "Triage a report"],
  ["drift", "Drift monitor"],
  ["labels", "Reporter vs triager"],
];

export default function App() {
  const [tab, setTab] = useState("triage");
  const [info, setInfo] = useState(null);
  const [err, setErr] = useState(null);

  useEffect(() => {
    fetch("/api/model")
      .then((r) => (r.ok ? r.json() : Promise.reject(r.statusText)))
      .then(setInfo)
      .catch(() => setErr("The API is not reachable. Start it with: uvicorn api:app --app-dir app/backend --port 8000"));
  }, []);

  return (
    <div className="page">
      <header className="top">
        <div>
          <h1>Severity triage assistant</h1>
          <p className="sub">
            Leak-free ordinal severity model with calibrated thresholds
            {info && (
              <>
                {" "}· trained on {info.data} ({info.n_train_val_test[0].toLocaleString()} reports) · test Macro-F1{" "}
                {info.test.macro_f1.toFixed(3)} from {info.test_period_start}
              </>
            )}
          </p>
        </div>
        <nav>
          {TABS.map(([k, label]) => (
            <button key={k} className={tab === k ? "tab on" : "tab"} onClick={() => setTab(k)}>
              {label}
            </button>
          ))}
        </nav>
      </header>
      {err && <div className="error">{err}</div>}
      <main>
        {tab === "triage" && <Triage info={info} />}
        {tab === "drift" && <Drift />}
        {tab === "labels" && <Labels />}
      </main>
      <footer>
        Kongu Engineering College · Department of Computer Science and Design · 8th-semester project
      </footer>
    </div>
  );
}
