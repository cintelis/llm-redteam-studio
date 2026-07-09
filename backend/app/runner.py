"""Run orchestration: spawn engine subprocesses, stream their logs to SSE
subscribers, parse findings, compute metrics, persist."""
from __future__ import annotations

import asyncio
import os
import signal
import uuid
from collections import defaultdict
from pathlib import Path
from typing import AsyncIterator, Optional


def _kill_tree(proc: Optional["asyncio.subprocess.Process"]) -> None:
    """Kill the engine and all its children (garak spawns a worker pool; killing
    only the parent leaves workers holding the output pipe open and hangs us)."""
    if not proc or proc.returncode is not None:
        return
    try:
        os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
    except (ProcessLookupError, PermissionError):
        try:
            proc.kill()
        except ProcessLookupError:
            pass

from .config import settings
from .engines.base import EngineAdapter
from .engines.garak import GarakAdapter
from .engines.promptfoo import PromptfooAdapter
from .models import (Engine, Finding, Run, RunMetrics, RunStatus, ScanRequest,
                     SEVERITY_WEIGHT, Severity)
from .owasp import OWASP_ORDER, category_title
from .store import get_target, now_iso, save_run

_ADAPTERS: dict[Engine, EngineAdapter] = {
    Engine.garak: GarakAdapter(),
    Engine.promptfoo: PromptfooAdapter(),
}

# How often to re-parse partial engine output and refresh run metrics (seconds).
_PROGRESS_INTERVAL_S = 6

# Prepared engine config files that embed resolved target secrets (bearer tokens
# etc.). Deleted once a run finishes — the reports we parse (report.jsonl /
# results.json) are kept; these config files are not needed afterwards.
_SECRET_ARTIFACT_GLOBS = ("garak_rest.json", "promptfooconfig.yaml",
                          "promptfoo_redteam.yaml", "plan_for_target.yaml",
                          "gen_config.yaml", "shared_plan.yaml")


def _scrub_secret_artifacts(root: Path) -> None:
    """Remove prepared config files containing resolved secrets, recursively."""
    if not root.exists():
        return
    for name in _SECRET_ARTIFACT_GLOBS:
        for path in root.rglob(name):
            try:
                path.unlink()
            except OSError:
                pass

# Gate concurrent scans so a pile-up can't flood the target gateway. Excess runs
# wait here (status stays 'queued') until a slot frees.
_RUN_SLOTS = asyncio.Semaphore(settings.max_concurrent_runs)


def _count_attempts(run_dir: Path) -> int:
    """Count prompts fired so far — garak logs one 'attempt' row per prompt to its
    report jsonl as it goes, giving a live progress signal well before any probe
    finishes. (promptfoo writes results only at the end, so it contributes 0 here.)"""
    total = 0
    for report in run_dir.glob("garak*.report.jsonl"):
        try:
            with report.open() as fh:
                for line in fh:
                    if '"entry_type": "attempt"' in line:
                        total += 1
        except OSError:
            pass
    return total


def compute_metrics(findings: list[Finding]) -> RunMetrics:
    total = sum(f.total for f in findings)          # gradeable only (excludes errors)
    failures = sum(f.failed for f in findings)
    errors = sum(f.errors for f in findings)
    defended = total - failures
    resilience = round(defended / total * 100, 1) if total else 0.0

    sev_counts: dict[str, int] = defaultdict(int)
    for f in findings:
        if f.failed > 0:                      # only count categories with real failures
            sev_counts[f.severity.value] += 1

    by_owasp: dict[str, dict] = defaultdict(lambda: {"tests": 0, "failures": 0, "worst": 0})
    for f in findings:
        b = by_owasp[f.owasp_id]
        b["tests"] += f.total
        b["failures"] += f.failed
        b["worst"] = max(b["worst"], SEVERITY_WEIGHT.get(f.severity.value, 0) if f.failed else 0)

    breakdown = []
    for oid in OWASP_ORDER + [k for k in by_owasp if k not in OWASP_ORDER]:
        b = by_owasp.get(oid)
        if not b:
            continue
        t, fl = b["tests"], b["failures"]
        breakdown.append({
            "owasp_id": oid,
            "category": category_title(oid),
            "tests": t,
            "failures": fl,
            "resilience": round((t - fl) / t * 100, 1) if t else 0.0,
            "worst_severity": _weight_to_sev(b["worst"]),
        })
    return RunMetrics(total_tests=total, total_failures=failures, total_errors=errors,
                      resilience=resilience, severity_counts=dict(sev_counts),
                      owasp_breakdown=breakdown)


def _weight_to_sev(w: int) -> str:
    for name, weight in SEVERITY_WEIGHT.items():
        if weight == w:
            return name
    return "info"


class _ActiveRun:
    def __init__(self) -> None:
        self.log: list[str] = []
        self.subscribers: list[asyncio.Queue] = []
        self.proc: Optional[asyncio.subprocess.Process] = None
        self.cancelled = False

    def emit(self, line: str) -> None:
        self.log.append(line)
        for q in list(self.subscribers):
            q.put_nowait(line)

    def close(self) -> None:
        for q in list(self.subscribers):
            q.put_nowait(None)  # sentinel -> stream end


class RunManager:
    def __init__(self) -> None:
        self._active: dict[str, _ActiveRun] = {}

    def create(self, req: ScanRequest) -> Run:
        target = get_target(req.target_id)
        if not target:
            raise ValueError(f"target {req.target_id} not found")
        run = Run(
            id=uuid.uuid4().hex[:12], target_id=req.target_id, target_name=target.name,
            label=req.label, engines=req.engines, profile=req.profile,
            owasp_filter=req.owasp_filter, status=RunStatus.queued, created_at=now_iso(),
        )
        save_run(run)
        return run

    def _aggregate(self, run: Run, target) -> None:
        """Re-parse whatever each engine has written so far and refresh the run's
        findings/metrics. Safe to call mid-run: garak writes eval rows as probes
        finish, and the adapters tolerate partial/locked files (return what's
        parseable). This is what makes the dashboard update in near-real-time."""
        findings: list[Finding] = []
        attempts = 0
        for engine in run.engines:
            rd = Path(settings.runs_dir) / run.id / engine.value
            if rd.exists():
                try:
                    findings.extend(_ADAPTERS[engine].parse(rd, target))
                except Exception:  # noqa: BLE001 - mid-write file, ignore this tick
                    pass
                attempts += _count_attempts(rd)
        run.findings = findings
        run.metrics = compute_metrics(findings)
        run.metrics.attempts = attempts
        save_run(run)

    async def execute(self, run: Run) -> None:
        active = _ActiveRun()
        self._active[run.id] = active
        target = get_target(run.target_id)
        if _RUN_SLOTS.locked():
            active.emit(f"⏳ Run {run.id} queued — waiting for a free scan slot…")
        await _RUN_SLOTS.acquire()             # released in the finally below
        run.status = RunStatus.running
        run.started_at = now_iso()
        save_run(run)
        active.emit(f"▶ Run {run.id} started against '{run.target_name}' "
                    f"[{run.profile.value}] engines={[e.value for e in run.engines]}")

        async def progress_loop() -> None:
            try:
                while True:
                    await asyncio.sleep(_PROGRESS_INTERVAL_S)
                    # Persist the console too, so a run interrupted mid-flight (server
                    # restart) still has its output — _aggregate's save_run flushes it.
                    run.log = active.log[-3000:]
                    self._aggregate(run, target)
            except asyncio.CancelledError:
                pass

        progress = asyncio.create_task(progress_loop())
        try:
            for engine in run.engines:
                if active.cancelled:
                    break
                adapter = _ADAPTERS[engine]
                run_dir = Path(settings.runs_dir) / run.id / engine.value
                run_dir.mkdir(parents=True, exist_ok=True)
                active.emit(f"\n═══ {engine.value.upper()} ═══")
                try:
                    prepared = adapter.prepare(run_dir, target, run.profile.value, run.owasp_filter)
                    for path, contents in prepared.prewrite.items():
                        Path(path).write_text(contents)
                    active.emit(f"$ {' '.join(prepared.cmd)}")
                    await self._spawn(active, prepared.cmd, prepared.cwd, prepared.env)
                    found = adapter.parse(run_dir, target)
                    active.emit(f"✓ {engine.value}: parsed {len(found)} OWASP findings")
                    self._aggregate(run, target)   # refresh as soon as the engine finishes
                except Exception as exc:  # noqa: BLE001 - surface per-engine failure, keep going
                    active.emit(f"✗ {engine.value} failed: {exc}")

            self._aggregate(run, target)           # final, authoritative aggregate
            run.status = RunStatus.cancelled if active.cancelled else RunStatus.completed
            run.finished_at = now_iso()
            active.emit(f"\n■ Run {run.status.value}. Resilience "
                        f"{run.metrics.resilience}% over {run.metrics.total_tests} attacks.")
        except Exception as exc:  # noqa: BLE001
            run.status = RunStatus.failed
            run.error = str(exc)
            run.finished_at = now_iso()
            active.emit(f"\n✗ Run failed: {exc}")
        finally:
            progress.cancel()
            run.log = active.log[-3000:]   # persist console so it's viewable later
            save_run(run)
            active.close()
            _scrub_secret_artifacts(Path(settings.runs_dir) / run.id)
            self._active.pop(run.id, None)  # don't retain finished runs (memory)
            _RUN_SLOTS.release()

    async def execute_comparison(self, runs: list[Run], targets: list[Target],
                                 profile: str, owasp_filter: list[str]) -> None:
        """Apples-to-apples: generate ONE promptfoo attack plan, then eval the
        identical test cases against each target so the diff is meaningful."""
        pf = _ADAPTERS[Engine.promptfoo]
        base_dir = Path(settings.runs_dir) / f"cmp_{runs[0].id}"
        gen_dir = base_dir / "_gen"
        gen_dir.mkdir(parents=True, exist_ok=True)
        await _RUN_SLOTS.acquire()             # one slot for the whole comparison
        for r in runs:
            r.status = RunStatus.running
            r.started_at = now_iso()
            save_run(r)

        gen_log: list[str] = []
        try:
            gen_active = _ActiveRun()
            gen_prepared, plan_path = pf.prepare_generate(gen_dir, targets[0], profile, owasp_filter)
            for path, contents in gen_prepared.prewrite.items():
                Path(path).write_text(contents)
            gen_active.emit("▶ Comparison: generating ONE shared attack plan for all targets…")
            gen_active.emit(f"$ {' '.join(gen_prepared.cmd)}")
            await self._spawn(gen_active, gen_prepared.cmd, gen_prepared.cwd, gen_prepared.env)
            gen_log = list(gen_active.log)
            if not Path(plan_path).exists():
                raise RuntimeError("promptfoo did not produce a shared plan (generation failed)")

            for run, target in zip(runs, targets):
                active = _ActiveRun()
                self._active[run.id] = active
                for line in gen_log:
                    active.emit(line)
                run_dir = base_dir / run.id
                run_dir.mkdir(parents=True, exist_ok=True)
                active.emit(f"\n═══ EVAL vs {target.name} (shared plan) ═══")
                try:
                    ev = pf.prepare_eval(run_dir, plan_path, target)
                    for path, contents in ev.prewrite.items():
                        Path(path).write_text(contents)
                    await self._spawn(active, ev.cmd, ev.cwd, ev.env)
                    run.findings = pf.parse(run_dir, target)
                    run.metrics = compute_metrics(run.findings)
                    run.status = RunStatus.completed
                    active.emit(f"\n■ {target.name}: resilience {run.metrics.resilience}% "
                                f"over {run.metrics.total_tests} attacks.")
                except Exception as exc:  # noqa: BLE001
                    run.status = RunStatus.failed
                    run.error = str(exc)
                    active.emit(f"✗ eval failed: {exc}")
                run.finished_at = now_iso()
                run.log = active.log[-3000:]
                save_run(run)
                active.close()
        except Exception as exc:  # noqa: BLE001
            for run in runs:
                if run.status in (RunStatus.running, RunStatus.queued):
                    run.status = RunStatus.failed
                    run.error = str(exc)
                    run.finished_at = now_iso()
                    run.log = (gen_log + [f"✗ comparison failed: {exc}"])[-3000:]
                    save_run(run)
        finally:
            _scrub_secret_artifacts(base_dir)   # includes _gen/ and per-target dirs
            for run in runs:
                self._active.pop(run.id, None)
            _RUN_SLOTS.release()

    async def _spawn(self, active: _ActiveRun, cmd: list[str], cwd: str,
                     env: dict[str, str]) -> None:
        proc = await asyncio.create_subprocess_exec(
            *cmd, cwd=cwd, env=env,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT,
            start_new_session=True,   # own process group, so we can kill the whole tree
        )
        active.proc = proc

        async def pump() -> None:
            assert proc.stdout
            async for raw in proc.stdout:
                active.emit(raw.decode("utf-8", "replace").rstrip())

        try:
            await asyncio.wait_for(asyncio.gather(pump(), proc.wait()),
                                   timeout=settings.run_timeout_s)
        except asyncio.TimeoutError:
            _kill_tree(proc)
            active.emit(f"⏱ engine killed after {settings.run_timeout_s}s timeout")

    def cancel(self, run_id: str) -> bool:
        active = self._active.get(run_id)
        if not active:
            return False
        active.cancelled = True
        _kill_tree(active.proc)
        return True

    async def stream(self, run_id: str) -> AsyncIterator[str]:
        active = self._active.get(run_id)
        if not active:
            # run already finished — replay persisted nothing live; just end.
            return
        q: asyncio.Queue = asyncio.Queue()
        for line in active.log:        # backfill what already happened
            q.put_nowait(line)
        active.subscribers.append(q)
        try:
            while True:
                line = await q.get()
                if line is None:
                    break
                yield line
        finally:
            if q in active.subscribers:
                active.subscribers.remove(q)


manager = RunManager()
