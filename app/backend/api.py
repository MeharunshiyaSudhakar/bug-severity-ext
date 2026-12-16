"""Triage assistant API (FastAPI).

  uvicorn api:app --app-dir app/backend --port 8000     # then open http://localhost:8000
  (model: app/backend/artifacts/$TRIAGE_MODEL.joblib; the React app is served from app/frontend/dist once built)

GET  /api/health                 status and loaded model
GET  /api/model                  model metadata (data, protocol, test metrics, reliability by confidence)
POST /api/predict                {title, description?, component?, reporter_severity?} -> prediction with explanation
GET  /api/drift                  windowed results of the drift study (static vs updated models)
GET  /api/labels                 headline numbers of the filed-vs-final label study
"""
from __future__ import annotations
import csv, json, os, sys
from pathlib import Path
import joblib
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(HERE))
import triage_model  # noqa: F401  (needed to unpickle the model class)

NAME = os.environ.get("TRIAGE_MODEL", "msr2013")
ART = Path(os.environ.get("TRIAGE_ARTIFACTS", HERE / "artifacts"))
RESULTS = Path(os.environ.get("TRIAGE_RESULTS", ROOT / "results"))

app = FastAPI(title="Severity triage assistant", version="0.1")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["GET", "POST"], allow_headers=["*"])
_model, _meta = None, None


def model():
    global _model, _meta
    if _model is None:
        p = ART / f"{NAME}.joblib"
        if not p.exists():
            raise HTTPException(503, f"model file {p.name} not found; run app/backend/train.py first")
        _model = joblib.load(p)
        _meta = json.loads((ART / f"{NAME}.json").read_text())
    return _model, _meta


class Report(BaseModel):
    title: str = Field(..., min_length=3, max_length=500)
    description: str = Field("", max_length=20000)
    component: str | None = None
    reporter_severity: str | None = Field(None, description="the severity the reporter chose, e.g. normal, major, S2")


@app.get("/api/health")
def health():
    return {"status": "ok", "model": NAME, "loaded": _model is not None}


@app.get("/api/model")
def model_info():
    return model()[1]


@app.post("/api/predict")
def predict(r: Report):
    m, _ = model()
    return m.predict(r.title, r.description, r.component, r.reporter_severity)


@app.get("/api/drift")
def drift(dataset: str = "msr2013"):
    p = RESULTS / f"drift_{dataset}" / "windows.csv"
    if not p.exists():
        raise HTTPException(404, f"no drift results for {dataset}")
    rows = list(csv.DictReader(p.open()))
    keep = ("window", "start", "end", "n_test", "strategy", "macro_f1", "qwk", "mae", "recall_high", "oov", "share_high")
    summ = json.loads((p.parent / "summary.json").read_text())
    return {"windows": [{k: r[k] for k in keep if k in r} for r in rows],
            "pooled": {s: {k: v[k] for k in ("macro_f1", "qwk", "mae")} for s, v in summ["pooled"].items()},
            "paired": {k: {"diff_macro_f1": v["bootstrap"]["macro_f1"]["diff"], "ci95": v["bootstrap"]["macro_f1"]["ci95"],
                           "windows_better": v["windows_better"], "windows_worse": v["windows_worse"],
                           "wilcoxon_p_holm": v["wilcoxon_p_holm"]} for k, v in summ["paired"].items()}}


DIST = ROOT / "app" / "frontend" / "dist"


@app.get("/api/labels")
def labels(dataset: str = "msr2013"):
    p = RESULTS / f"labels_{dataset}" / "summary.json"
    if not p.exists():
        raise HTTPException(404, f"no label study for {dataset}")
    s = json.loads(p.read_text())
    return {"filing_vs_final": s["filing_vs_final"], "test_metrics": s["test_metrics"],
            "change_detector": s["change_detector"]}


# The built React app (npm run build in app/frontend) is served from the same port, so the demo is one command.
if DIST.exists():
    from fastapi.staticfiles import StaticFiles
    app.mount("/", StaticFiles(directory=DIST, html=True), name="app")
