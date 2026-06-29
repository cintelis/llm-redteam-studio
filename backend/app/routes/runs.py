import asyncio

from fastapi import APIRouter, HTTPException
from fastapi.responses import HTMLResponse
from sse_starlette.sse import EventSourceResponse

from ..diff import compute_diff
from ..models import Run, ScanRequest
from ..report import render_run_report
from ..runner import manager
from .. import store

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
