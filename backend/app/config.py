"""Runtime configuration. Override any value via environment variables
(prefix LRTS_) or a .env file in the backend working directory."""
from __future__ import annotations

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent          # backend/
DATA_DIR = BASE_DIR / "data"
RUNS_DIR = DATA_DIR / "runs"                               # per-run engine artifacts


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="LRTS_", env_file=".env", extra="ignore")

    db_path: str = str(DATA_DIR / "studio.db")
    runs_dir: str = str(RUNS_DIR)

    # Engine binaries. garak runs as a python module; promptfoo via npx by default
    # so no global install is required.
    garak_cmd: str = "garak"
    promptfoo_cmd: str = "npx --yes promptfoo@latest"

    # CORS origin for the Vite dev server.
    frontend_origin: str = "http://localhost:5173"

    # Hard ceiling on a single engine run (seconds) before it is killed.
    run_timeout_s: int = 3600

    # Per-request read timeout for garak's REST generator (seconds). The default
    # garak value (20s) is too short for non-streaming gateways behind an ALB,
    # and a single slow response aborts the whole probe run.
    rest_timeout_s: int = 120

    # Max scans executing at once. Excess runs stay 'queued' and start as slots
    # free — protects the target gateway from a pile-up of concurrent scans.
    max_concurrent_runs: int = 2


settings = Settings()
DATA_DIR.mkdir(parents=True, exist_ok=True)
Path(settings.runs_dir).mkdir(parents=True, exist_ok=True)
