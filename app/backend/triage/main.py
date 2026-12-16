"""The FastAPI application: routers, start-up (tables, model registry) and the built React app."""
from __future__ import annotations
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from .config import settings
from .db import SessionLocal, init_db
from .routers import admin, auth, dashboard, drift, imports, models_admin, predict, projects, reports, triage, users
from .services import predictor


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    with SessionLocal() as db:
        predictor.register_artifacts(db)
    yield


def create_app(serve_frontend: bool = True) -> FastAPI:
    app = FastAPI(title="Severity Triage System", version="1.0", lifespan=lifespan,
                  description="Leak-free, drift-aware bug severity triage. See docs/DESIGN.md.")
    app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
                       allow_methods=["*"], allow_headers=["*"])
    @app.middleware("http")
    async def security_headers(request, call_next):
        resp = await call_next(request)
        h = resp.headers
        h.setdefault("X-Content-Type-Options", "nosniff")
        h.setdefault("X-Frame-Options", "DENY")
        h.setdefault("Referrer-Policy", "no-referrer")
        h.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        if not request.url.path.startswith(("/docs", "/redoc")):          # the API docs page loads its own scripts
            h.setdefault("Content-Security-Policy", "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
                                                    "object-src 'none'; base-uri 'self'; frame-ancestors 'none'")
        if request.url.path.startswith("/api/"):
            h.setdefault("Cache-Control", "no-store")
        return resp

    for r in (auth, admin, users, projects, reports, triage, imports, models_admin, drift, dashboard, predict):
        app.include_router(r.router)

    @app.get("/api/health", tags=["status"])
    def health():
        return {"status": "ok"}

    if serve_frontend and settings.frontend_dist.exists():
        from fastapi.staticfiles import StaticFiles
        app.mount("/", StaticFiles(directory=settings.frontend_dist, html=True), name="app")
    return app


app = create_app()
