import asyncio
import uuid

from fastapi import APIRouter, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field
from sse_starlette.sse import EventSourceResponse

from ..diff import compute_diff
from ..models import Engine, Run, RunStatus, ScanProfile, ScanRequest
from ..report import render_run_report
from ..runner import manager
from .. import store


class CompareTargetsRequest(BaseModel):
    base_target_id: int
    head_target_id: int
    profile: ScanProfile = ScanProfile.standard
    owasp_filter: list[str] = Field(default_factory=list)
    label: str = ""


class CleanupRequest(BaseModel):
    statuses: list[str] = Field(default_factory=lambda: ["cancelled", "failed"])

router = APIRouter(prefix="/api/runs", tags=["runs"])


@router.get("", response_model=list[Run])
def list_runs() -> list[Run]:
    return store.list_runs()


@router.post("", response_model=Run, status_code=201)
async def start_run(req: ScanRequest) -> Run:
    try:
        run = manager.create(req)
    except ValueError as exc:
        raise HTTPException(404, str(exc))
    # fire-and-forget; progress is observable via /stream and polling /runs/{id}
    asyncio.create_task(manager.execute(run))
    return run


def _launch_like(old: Run) -> Run:
    """Create + start a fresh run reusing an existing run's configuration."""
    req = ScanRequest(target_id=old.target_id, engines=old.engines, profile=old.profile,
                      owasp_filter=old.owasp_filter, label=old.label or "")
    run = manager.create(req)          # raises ValueError if the target is gone
    asyncio.create_task(manager.execute(run))
    return run


@router.post("/{run_id}/rerun", response_model=Run, status_code=201)
async def rerun_run(run_id: str) -> Run:
    old = store.get_run(run_id)
    if not old:
        raise HTTPException(404, "run not found")
    try:
        return _launch_like(old)
    except ValueError as exc:
        raise HTTPException(404, str(exc))


@router.post("/rerun-failed")
async def rerun_failed() -> dict:
    """Re-launch every failed/cancelled run, deduped by config so identical
    scans aren't launched twice. New runs queue behind the concurrency cap."""
    started: list[str] = []
    seen: set[tuple] = set()
    for r in store.list_runs():
        if r.status not in (RunStatus.failed, RunStatus.cancelled):
            continue
        key = (r.target_id, r.profile, tuple(e.value for e in r.engines), tuple(sorted(r.owasp_filter)))
        if key in seen:
            continue
        seen.add(key)
        try:
            started.append(_launch_like(r).id)
        except ValueError:
            continue        # target deleted — skip
    return {"started": started, "count": len(started)}


@router.post("/cleanup")
def cleanup_runs(req: CleanupRequest) -> dict:
    # never delete active runs — they must be cancelled first
    safe = [s for s in req.statuses if s in ("cancelled", "failed", "completed")]
    return {"deleted": store.delete_runs_by_status(safe)}


@router.delete("/{run_id}", status_code=204)
def delete_run(run_id: str) -> None:
    run = store.get_run(run_id)
    if not run:
        raise HTTPException(404, "run not found")
    if run.status in (RunStatus.running, RunStatus.queued):
        raise HTTPException(409, "cancel the run before deleting it")
    store.delete_run(run_id)


@router.get("/{run_id}", response_model=Run)
def get_run(run_id: str) -> Run:
    run = store.get_run(run_id)
    if not run:
        raise HTTPException(404, "run not found")
    return run


@router.post("/{run_id}/cancel")
def cancel_run(run_id: str) -> dict:
    return {"cancelled": manager.cancel(run_id)}


@router.get("/{run_id}/report", response_class=HTMLResponse)
def run_report(run_id: str, download: bool = False) -> HTMLResponse:
    run = store.get_run(run_id)
    if not run:
        raise HTTPException(404, "run not found")
    headers = {}
    if download:
        safe = "".join(c if c.isalnum() else "-" for c in (run.label or run.target_name))[:40]
        headers["Content-Disposition"] = f'attachment; filename="redteam-{safe}-{run.id}.html"'
    return HTMLResponse(render_run_report(run), headers=headers)


@router.post("/compare-targets")
async def compare_targets(req: CompareTargetsRequest) -> dict:
    base_t = store.get_target(req.base_target_id)
    head_t = store.get_target(req.head_target_id)
    if not base_t or not head_t:
        raise HTTPException(404, "one or both targets not found")

    def mk(target, tag: str) -> Run:
        return Run(id=uuid.uuid4().hex[:12], target_id=target.id, target_name=target.name,
                   label=f"{req.label or 'comparison'} · {tag}",
                   engines=[Engine.promptfoo], profile=req.profile,
                   owasp_filter=req.owasp_filter, status=RunStatus.queued,
                   created_at=store.now_iso())

    base_run = mk(base_t, f"A baseline ({base_t.name})")
    head_run = mk(head_t, f"B ({head_t.name})")
    store.save_run(base_run)
    store.save_run(head_run)
    asyncio.create_task(manager.execute_comparison(
        [base_run, head_run], [base_t, head_t], req.profile.value, req.owasp_filter))
    return {"base_run_id": base_run.id, "head_run_id": head_run.id}


@router.get("/{base_id}/compare/{head_id}")
def compare_runs(base_id: str, head_id: str) -> dict:
    base, head = store.get_run(base_id), store.get_run(head_id)
    if not base or not head:
        raise HTTPException(404, "one or both runs not found")
    return compute_diff(base, head)


@router.get("/{run_id}/stream")
async def stream_run(run_id: str) -> EventSourceResponse:
    if not store.get_run(run_id):
        raise HTTPException(404, "run not found")

    async def gen():
        async for line in manager.stream(run_id):
            yield {"event": "log", "data": line}
        run = store.get_run(run_id)
        yield {"event": "done", "data": run.status.value if run else "unknown"}

    return EventSourceResponse(gen())
