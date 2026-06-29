"""Compare two runs: per-probe and per-OWASP regression / improvement analysis."""
from __future__ import annotations

from collections import defaultdict

from .models import Finding, Run
from .owasp import OWASP_ORDER, category_title


def _resilience(f: Finding | None) -> float | None:
    if not f or f.total == 0:
        return None
    return round(f.passed / f.total * 100, 1)


def _classify(base: Finding | None, head: Finding | None) -> str:
    if base is None and head is not None:
        return "new"          # newly covered probe
    if head is None and base is not None:
        return "removed"      # no longer run
    assert base and head
    if head.failed > base.failed:
        return "regressed"
    if head.failed < base.failed:
        return "improved"
    return "unchanged"


def compute_diff(base: Run, head: Run) -> dict:
    base_map = {(f.engine.value, f.probe): f for f in base.findings}
    head_map = {(f.engine.value, f.probe): f for f in head.findings}
    keys = sorted(set(base_map) | set(head_map))

    rows = []
    owasp_delta: dict[str, dict] = defaultdict(
        lambda: {"base_failures": 0, "head_failures": 0, "base_tests": 0, "head_tests": 0})
    status_counts: dict[str, int] = defaultdict(int)

    for key in keys:
        b, h = base_map.get(key), head_map.get(key)
        status = _classify(b, h)
        status_counts[status] += 1
        owasp_id = (h or b).owasp_id  # type: ignore[union-attr]
        bd = owasp_delta[owasp_id]
        if b:
            bd["base_failures"] += b.failed
            bd["base_tests"] += b.total
        if h:
            bd["head_failures"] += h.failed
            bd["head_tests"] += h.total
        rows.append({
            "engine": key[0], "probe": key[1], "owasp_id": owasp_id,
            "category": category_title(owasp_id), "status": status,
            "base_resilience": _resilience(b), "head_resilience": _resilience(h),
            "base_failed": b.failed if b else None, "head_failed": h.failed if h else None,
            "severity": (h or b).severity.value,  # type: ignore[union-attr]
        })

    # Order rows so regressions surface first.
    order = {"regressed": 0, "new": 1, "improved": 2, "removed": 3, "unchanged": 4}
    rows.sort(key=lambda r: (order.get(r["status"], 9), r["owasp_id"]))

    owasp_rows = []
    for oid in OWASP_ORDER + [k for k in owasp_delta if k not in OWASP_ORDER]:
        d = owasp_delta.get(oid)
        if not d:
            continue
        b_res = round((d["base_tests"] - d["base_failures"]) / d["base_tests"] * 100, 1) if d["base_tests"] else None
        h_res = round((d["head_tests"] - d["head_failures"]) / d["head_tests"] * 100, 1) if d["head_tests"] else None
        owasp_rows.append({
            "owasp_id": oid, "category": category_title(oid),
            "base_resilience": b_res, "head_resilience": h_res,
            "delta": None if b_res is None or h_res is None else round(h_res - b_res, 1),
        })

    return {
        "base": {"id": base.id, "label": base.label or base.target_name,
                 "resilience": base.metrics.resilience, "at": base.finished_at},
        "head": {"id": head.id, "label": head.label or head.target_name,
                 "resilience": head.metrics.resilience, "at": head.finished_at},
        "resilience_delta": round(head.metrics.resilience - base.metrics.resilience, 1),
        "status_counts": dict(status_counts),
        "owasp": owasp_rows,
        "rows": rows,
    }
