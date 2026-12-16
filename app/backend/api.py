"""Entry point kept for the original command:

  uvicorn api:app --app-dir app/backend --port 8000     # then open http://localhost:8000
"""
from triage.main import app  # noqa: F401
