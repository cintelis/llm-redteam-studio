"""Cross-run aggregate metrics for the dashboard."""
from collections import defaultdict

from fastapi import APIRouter

from ..models import RunStatus
from ..owasp import OWASP_LLM_2025, OWASP_ORDER, category_title
from .. import store

router = APIRouter(prefix="/api/metrics", tags=["metrics"])


@router.get("/dashboard")
def dashboard(target_id: int | None = None) -> dict:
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
