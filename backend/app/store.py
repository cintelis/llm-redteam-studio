"""Tiny SQLite persistence layer. Targets live in their own table; runs store
their findings/metrics as JSON blobs since they are always read whole."""
from __future__ import annotations

import json
import shutil
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator, Optional

from .config import settings
from .models import Run, RunStatus, Target, TargetCreate

_SCHEMA = """
CREATE TABLE IF NOT EXISTS targets (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    name        TEXT NOT NULL,
    type        TEXT NOT NULL,
    spec        TEXT NOT NULL,            -- JSON {http?, provider?}
    notes       TEXT DEFAULT '',
    created_at  TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS runs (
    id          TEXT PRIMARY KEY,
    target_id   INTEGER,
    payload     TEXT NOT NULL,            -- full Run JSON
    status      TEXT NOT NULL,
    created_at  TEXT NOT NULL
);
"""


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@contextmanager
def _conn() -> Iterator[sqlite3.Connection]:
    # busy_timeout lets a writer wait for a lock instead of failing immediately;
    # WAL lets the dashboard read while a run's progress loop writes. Both matter
    # because concurrent runs each rewrite their Run blob every few seconds.
    conn = sqlite3.connect(settings.db_path, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA busy_timeout=30000")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    with _conn() as c:
        c.executescript(_SCHEMA)


# ── targets ──────────────────────────────────────────────────────────────────
def create_target(t: TargetCreate) -> Target:
    spec = {"http": t.http.model_dump() if t.http else None,
            "provider": t.provider.model_dump() if t.provider else None,
            "custom": t.custom.model_dump() if t.custom else None,
            "purpose": t.purpose}
    created = now_iso()
    with _conn() as c:
        cur = c.execute(
            "INSERT INTO targets(name,type,spec,notes,created_at) VALUES(?,?,?,?,?)",
            (t.name, t.type.value, json.dumps(spec), t.notes, created),
        )
        tid = cur.lastrowid
    return get_target(tid)  # type: ignore[return-value]


def _row_to_target(row: sqlite3.Row) -> Target:
    spec = json.loads(row["spec"])
    return Target(
        id=row["id"], name=row["name"], type=row["type"], notes=row["notes"],
        created_at=row["created_at"], http=spec.get("http"), provider=spec.get("provider"),
        custom=spec.get("custom"), purpose=spec.get("purpose", ""),
    )


def get_target(tid: int) -> Optional[Target]:
    with _conn() as c:
        row = c.execute("SELECT * FROM targets WHERE id=?", (tid,)).fetchone()
    return _row_to_target(row) if row else None


def list_targets() -> list[Target]:
    with _conn() as c:
        rows = c.execute("SELECT * FROM targets ORDER BY id DESC").fetchall()
    return [_row_to_target(r) for r in rows]


def update_target(tid: int, t: TargetCreate) -> Optional[Target]:
    spec = {"http": t.http.model_dump() if t.http else None,
            "provider": t.provider.model_dump() if t.provider else None,
            "custom": t.custom.model_dump() if t.custom else None,
            "purpose": t.purpose}
    with _conn() as c:
        cur = c.execute(
            "UPDATE targets SET name=?, type=?, spec=?, notes=? WHERE id=?",
            (t.name, t.type.value, json.dumps(spec), t.notes, tid),
        )
        if cur.rowcount == 0:
            return None
    return get_target(tid)


def delete_target(tid: int) -> None:
    with _conn() as c:
        c.execute("DELETE FROM targets WHERE id=?", (tid,))


# ── runs ─────────────────────────────────────────────────────────────────────
def save_run(run: Run) -> None:
    with _conn() as c:
        c.execute(
            "INSERT INTO runs(id,target_id,payload,status,created_at) VALUES(?,?,?,?,?) "
            "ON CONFLICT(id) DO UPDATE SET payload=excluded.payload, status=excluded.status",
            (run.id, run.target_id, run.model_dump_json(), run.status.value, run.created_at),
        )


def get_run(rid: str) -> Optional[Run]:
    with _conn() as c:
        row = c.execute("SELECT payload FROM runs WHERE id=?", (rid,)).fetchone()
    return Run.model_validate_json(row["payload"]) if row else None


def list_runs(limit: int = 200) -> list[Run]:
    with _conn() as c:
        rows = c.execute("SELECT payload FROM runs ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
    return [Run.model_validate_json(r["payload"]) for r in rows]


def _remove_run_artifacts(rid: str) -> None:
    """Delete a run's on-disk engine artifacts. These directories hold parsed
    reports AND the prepared engine config files (which contain resolved target
    secrets), so leaving them behind on delete both leaks disk and defeats the
    keep-secrets-out-of-storage intent. `cmp_<id>` is the comparison base dir."""
    base = Path(settings.runs_dir)
    for d in (base / rid, base / f"cmp_{rid}"):
        if d.is_dir():
            shutil.rmtree(d, ignore_errors=True)


def delete_run(rid: str) -> None:
    with _conn() as c:
        c.execute("DELETE FROM runs WHERE id=?", (rid,))
    _remove_run_artifacts(rid)


def delete_runs_by_status(statuses: list[str]) -> int:
    statuses = [s for s in statuses if s in ("cancelled", "failed", "completed", "queued")]
    if not statuses:
        return 0
    placeholders = ",".join("?" for _ in statuses)
    with _conn() as c:
        rows = c.execute(f"SELECT id FROM runs WHERE status IN ({placeholders})", statuses).fetchall()
        cur = c.execute(f"DELETE FROM runs WHERE status IN ({placeholders})", statuses)
        deleted = cur.rowcount
    for row in rows:
        _remove_run_artifacts(row["id"])
    return deleted


def reconcile_orphaned_runs() -> int:
    """Any run still 'running'/'queued' at startup was killed by a restart (its
    subprocess was a child of the previous process). Mark them failed so they
    don't hang forever showing 'running'."""
    fixed = 0
    for run in list_runs():
        if run.status in (RunStatus.running, RunStatus.queued):
            run.status = RunStatus.failed
            run.error = run.error or "Interrupted — the server restarted while this run was in progress."
            run.finished_at = run.finished_at or now_iso()
            save_run(run)
            fixed += 1
    return fixed
