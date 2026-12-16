"""Settings, read from environment variables (or defaults that work on a laptop)."""
from __future__ import annotations
import os, secrets
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]          # app/backend
ROOT = BACKEND.parents[1]                                # repository root


class Settings:
    def __init__(self):
        # where the SQLite database and the signing key live (a mounted volume in Docker)
        self.data_dir = Path(os.environ.get("TRIAGE_DATA_DIR", BACKEND))
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.database_url = os.environ.get("DATABASE_URL", f"sqlite:///{self.data_dir / 'triage.db'}")
        self.secret_key = os.environ.get("TRIAGE_SECRET") or self._local_secret(self.data_dir)
        self.token_hours = float(os.environ.get("TRIAGE_TOKEN_HOURS", "8"))
        self.artifacts = Path(os.environ.get("TRIAGE_ARTIFACTS", BACKEND / "artifacts"))
        self.model_name = os.environ.get("TRIAGE_MODEL", "msr2013")
        self.results = Path(os.environ.get("TRIAGE_RESULTS", ROOT / "results"))
        self.frontend_dist = ROOT / "app" / "frontend" / "dist"
        self.bugzilla_url = os.environ.get("TRIAGE_BUGZILLA_URL", "https://bugzilla.mozilla.org")
        self.github_api = os.environ.get("TRIAGE_GITHUB_API", "https://api.github.com")
        # historic data the shipped model was trained on; retraining adds triaged reports to it
        self.base_data = Path(os.environ.get("TRIAGE_BASE_DATA", BACKEND / "demo" / "msr2013_base.csv.gz"))

    @staticmethod
    def _local_secret(folder: Path) -> str:
        """A random signing key kept next to the database, so tokens survive restarts on one machine."""
        p = folder / ".secret_key"
        if not p.exists():
            p.write_text(secrets.token_hex(32))
        return p.read_text().strip()


settings = Settings()
