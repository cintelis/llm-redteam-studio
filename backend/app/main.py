"""LLM Red Team Studio — FastAPI entrypoint."""
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .config import settings
from .routes import metrics, runs, targets
from .store import init_db, reconcile_orphaned_runs

# Built frontend (present in the container / after `npm run build`).
DIST = Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"

app = FastAPI(title="LLM Red Team Studio", version="0.1.0",
              description="garak + promptfoo orchestration for OWASP LLM Top 10 testing")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_origin],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(targets.router)
app.include_router(runs.router)
app.include_router(metrics.router)


@app.on_event("startup")
def _startup() -> None:
    init_db()
    reconcile_orphaned_runs()


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok", "service": "llm-redteam-studio"}


# ── Serve the built SPA (single-port production mode) ────────────────────────
if DIST.is_dir():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa(full_path: str) -> FileResponse:
        # API routes are matched earlier; anything else is a client-side route.
        if full_path.startswith("api/"):
            raise HTTPException(404, "not found")
        return FileResponse(DIST / "index.html")
