"""LLM Red Team Studio — FastAPI entrypoint."""
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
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


@app.middleware("http")
async def _auth_gate(request: Request, call_next):
    """Optional shared-secret gate. Off unless LRTS_API_TOKEN is set. Guards the
    API only — /api/health and the SPA/static routes stay open so health checks
    and the app shell load. Accepts `Authorization: Bearer <token>` or X-API-Token."""
    token = settings.api_token
    path = request.url.path
    if token and path.startswith("/api/") and path != "/api/health":
        auth = request.headers.get("authorization", "")
        presented = auth[7:] if auth.lower().startswith("bearer ") else request.headers.get("x-api-token", "")
        if presented != token:
            return JSONResponse({"detail": "unauthorized"}, status_code=401)
    return await call_next(request)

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
