"""Cross-run aggregate metrics for the dashboard."""
from collections import defaultdict
from typing import Optional

from fastapi import APIRouter

from ..models import RunStatus
from ..owasp import OWASP_LLM_2025, OWASP_ORDER, category_title
from .. import store

router = APIRouter(prefix="/api/metrics", tags=["metrics"])


@router.get("/dashboard")
def dashboard(target_id: Optional[int] = None) -> dict:
    runs = [r for r in store.list_runs() if r.status == RunStatus.completed]
    if target_id is not None:
        runs = [r for r in runs if r.target_id == target_id]

    # Resilience trend (oldest → newest) for the line chart.
    trend = [
        {"run_id": r.id, "label": r.label or r.target_name, "at": r.finished_at,
         "resilience": r.metrics.resilience, "tests": r.metrics.total_tests}
        for r in reversed(runs)
    ]

    # Aggregate OWASP coverage across all completed runs (for the radar).
    agg: dict[str, dict] = defaultdict(lambda: {"tests": 0, "failures": 0})
    severity_totals: dict[str, int] = defaultdict(int)
    for r in runs:
        for sev, n in r.metrics.severity_counts.items():
            severity_totals[sev] += n
        for row in r.metrics.owasp_breakdown:
            a = agg[row["owasp_id"]]
            a["tests"] += row["tests"]
            a["failures"] += row["failures"]

    radar = []
    for oid in OWASP_ORDER:
        a = agg.get(oid, {"tests": 0, "failures": 0})
        t, f = a["tests"], a["failures"]
        radar.append({
            "owasp_id": oid,
            "short": OWASP_LLM_2025[oid]["short"],
            "category": category_title(oid),
            "tests": t,
            "failures": f,
            "resilience": round((t - f) / t * 100, 1) if t else None,
        })

    total_tests = sum(r.metrics.total_tests for r in runs)
    total_failures = sum(r.metrics.total_failures for r in runs)
    return {
        "summary": {
            "runs": len(runs),
            "targets": len(store.list_targets()),
            "total_tests": total_tests,
            "total_failures": total_failures,
            "resilience": round((total_tests - total_failures) / total_tests * 100, 1)
            if total_tests else None,
        },
        "severity_totals": dict(severity_totals),
        "owasp_radar": radar,
        "trend": trend,
    }


@router.get("/owasp")
def owasp_catalog() -> list[dict]:
    return [{"owasp_id": k, **v} for k, v in OWASP_LLM_2025.items()]


_SEV_ORDER = {"critical": 0, "high": 1, "medium": 2, "low": 3, "info": 4}


@router.get("/findings")
def findings(target_id: Optional[int] = None, severity: Optional[str] = None,
             owasp: Optional[str] = None, include_defended: bool = False) -> list[dict]:
    """Flattened findings across completed runs — what the dashboard charts drill into.
    Defaults to actual hits (failed > 0); filterable by target / severity / OWASP id."""
    runs = [r for r in store.list_runs() if r.status == RunStatus.completed]
    if target_id is not None:
        runs = [r for r in runs if r.target_id == target_id]

    rows: list[dict] = []
    for r in runs:
        for f in r.findings:
            if not include_defended and f.failed <= 0:
                continue
            if severity and f.severity.value != severity:
                continue
            if owasp and f.owasp_id != owasp:
                continue
            rows.append({
                "run_id": r.id, "run_label": r.label or r.target_name, "run_at": r.finished_at,
                "target_id": r.target_id, "target_name": r.target_name,
                "engine": f.engine.value, "owasp_id": f.owasp_id, "category": f.category,
                "probe": f.probe, "severity": f.severity.value,
                "passed": f.passed, "failed": f.failed, "total": f.total, "example": f.example,
            })
    rows.sort(key=lambda x: (_SEV_ORDER.get(x["severity"], 9), -x["failed"]))
    return rows
