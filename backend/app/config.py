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

    # Env vars a target's ${VAR} references may resolve to. ONLY these names are
    # substituted into a target's URL/headers — everything else is left literal.
    # This is a security boundary: it stops a user-registered target from
    # exfiltrating provider keys (e.g. a header `X: ${OPENAI_API_KEY}` pointed at
    # an attacker URL). List only the bearer/secret tokens targets legitimately
    # need. Comma-separated. Provider API keys are deliberately NOT included —
    # the engines still read them straight from their own environment.
    # NOTE: field name maps to env var LRTS_ + field name = LRTS_ALLOWED_ENV.
    allowed_env: str = "GRAPH_API_TOKEN"

    # Optional shared-secret gate. When set, every /api/* request (except
    # /api/health) must carry `Authorization: Bearer <token>` or `X-API-Token`.
    # Empty = open (safe only bound to localhost).
    api_token: str = ""

    # LLM judge for promptfoo (adversarial generation + grading). promptfoo
    # defaults to OpenAI; override here to use any OpenAI-compatible gateway.
    # Empty judge_provider => promptfoo's own default (needs a valid OPENAI_API_KEY).
    #   judge_provider   e.g. "openai:chat:DeepSeek-V3.1" (promptfoo provider id)
    #   judge_base_url   OpenAI-compatible base, e.g. "https://api.scx.ai/v1"
    #   judge_api_key_env  env var holding that gateway's key, e.g. "SCX_API"
    judge_provider: str = ""
    judge_base_url: str = ""
    judge_api_key_env: str = ""

    @property
    def allowed_env_set(self) -> set[str]:
        return {v.strip() for v in self.allowed_env.split(",") if v.strip()}


settings = Settings()
DATA_DIR.mkdir(parents=True, exist_ok=True)
Path(settings.runs_dir).mkdir(parents=True, exist_ok=True)
