# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## What this is

A web UI that orchestrates two open-source LLM red-teaming engines — **garak**
(NVIDIA, probe-based vuln scanning) and **promptfoo** (adversarial, LLM-judged) —
runs them as subprocesses against a registered target, and normalises both engines'
native reports into one `Finding` schema bucketed by the **OWASP Top 10 for LLM
Applications (2025)**. FastAPI backend + Vite/React frontend.

## Commands

**Backend** (from `backend/`):
```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt          # heavy: garak pulls torch/transformers
export OPENAI_API_KEY=sk-...             # promptfoo judge + provider targets
uvicorn app.main:app --reload --port 8000
```

**Frontend** (from `frontend/`):
```bash
npm install
npm run dev        # http://localhost:5173, proxies /api → :8000
npm run build      # tsc -b && vite build → frontend/dist (served by backend in prod)
```

**Docker** (single-port, bundles built SPA + both engines):
```bash
docker compose up --build   # host :8088 → container :8000
```

There is **no test suite, linter, or CI config** in this repo. Verify changes by
running the app.

## Platform requirement (important)

Despite the dev machine being Windows, **the backend requires a POSIX environment**
(Linux / WSL / the Docker image). It cannot run on native Windows because it uses:
- `os.killpg` / `os.getpgid` and `start_new_session=True` to kill the engine
  process *tree* (`runner.py` — garak spawns a worker pool; killing only the parent
  hangs the pipe).
- `sh -c` shell pipelines with `grep`/`tee`/`tail` to drive promptfoo (`engines/promptfoo.py`).

## Architecture

Request/data flow for a scan:
1. `routes/runs.py` `POST /api/runs` → `RunManager.create()` persists a `queued` Run,
   then `asyncio.create_task(manager.execute(run))` (fire-and-forget).
2. `runner.py` `RunManager.execute()` acquires a concurrency slot (`_RUN_SLOTS`
   semaphore, `settings.max_concurrent_runs`), then for each engine calls the
   adapter's `prepare()` → writes config files → spawns the subprocess → streams
   stdout to SSE subscribers → `parse()` → `_aggregate()`.
3. A `progress_loop` re-runs `_aggregate()` every `_PROGRESS_INTERVAL_S` (6s) so the
   dashboard updates mid-run. Adapters must tolerate partial/mid-write report files
   (return what parses, don't throw).
4. Findings → `compute_metrics()` → stored on the Run. The whole `Run` (findings,
   metrics, last 3000 log lines) is persisted as one JSON blob in SQLite.

### Key modules
- **`app/owasp.py`** — single source of truth. `GARAK_PREFIX_MAP` (probe module
  prefix → OWASP id) and `PROMPTFOO_PLUGIN_MAP` (plugin id → OWASP id). Both engines'
  output funnels through `map_garak_probe()` / `map_promptfoo_plugin()`. Any new
  probe/plugin support starts here.
- **`app/engines/base.py`** — `EngineAdapter` contract (`prepare()` → `PreparedRun`,
  `parse()` → `list[Finding]`). `severity_for()` derives severity from attack success
  rate (nudged up for high-impact categories). `resolve_env()` substitutes `${VAR}`
  from the environment so **secrets like bearer tokens live only in env, never in the
  stored target config / DB**.
- **`app/engines/garak.py`** / **`promptfoo.py`** — the two adapters. Each maps a
  Target + profile onto engine CLI args + config files. Probe/plugin sets are chosen
  per profile (`quick`/`standard`/`deep`) and narrowed by `owasp_filter`.
- **`app/store.py`** — SQLite. `targets` in a real table; `runs` store the full Run
  as a JSON `payload` (always read whole). `reconcile_orphaned_runs()` runs at
  startup to mark any still-`running`/`queued` run as failed (its subprocess died with
  the previous process).
- **`app/models.py`** — Pydantic schemas shared by API and adapters. `Finding` is the
  normalised unit; `passed`/`failed`/`total` = attacks defended/succeeded/attempted.
- **`app/main.py`** — mounts routers and, if `frontend/dist` exists, serves the built
  SPA with a catch-all route (production single-port mode).

### Frontend
Vite + React 19 + TypeScript + Tailwind v4 + Recharts + react-router. All server access
goes through `src/lib/api.ts` (typed wrappers over `fetch`); types in `src/lib/types.ts`.
Pages in `src/pages/` map 1:1 to routes in `App.tsx`. Charts live in `src/charts/`.

## Non-obvious engine gotchas

- **promptfoo grading is remote and email-gated.** `redteam run` grades via
  promptfoo's cloud service; the Dockerfile sets `PROMPTFOO_EMAIL` and runs
  `promptfoo config set email`. Local dev needs the same (`npx promptfoo config set
  email you@example.com`) or grading fails.
- **promptfoo shell command uses `;` not `&&`** on purpose (`promptfoo.py` `prepare()`):
  `redteam run` exits non-zero if any single test errors, but the eval is still created
  and exportable. The command captures the eval id from the log, then `export eval` it.
- **We do NOT use promptfoo's `owasp:llm` collection shorthand** — it auto-adds a bare
  `indirect-prompt-injection` that errors without an injection var. Plugins are listed
  explicitly from `PROMPTFOO_PLUGIN_MAP`; `prompt-injection`/`jailbreak` are *strategies*,
  not plugins.
- **garak probe names are version-pinned** (garak 0.15.1). Verify against
  `garak --list_probes` before changing `_QUICK`/`_STANDARD` sets.
- **`quick` profile is deliberately gentle** on the target (caps prompts) so a smoke
  test doesn't flood a production gateway.

### Apples-to-apples comparison
`execute_comparison()` (promptfoo only) generates **one** shared attack plan
(`prepare_generate`), then evals the identical test cases against each target
(`prepare_eval`) so the diff is meaningful — vs. the normal path which generates fresh
per run.

## Configuration

Backend env vars, prefix `LRTS_` (see `app/config.py`): `LRTS_DB_PATH`, `LRTS_RUNS_DIR`,
`LRTS_GARAK_CMD`, `LRTS_PROMPTFOO_CMD`, `LRTS_RUN_TIMEOUT_S`, `LRTS_REST_TIMEOUT_S`
(per-request timeout for garak's REST generator; default 120s — the garak default of
20s is too short for gateways behind an ALB), `LRTS_MAX_CONCURRENT_RUNS`,
`LRTS_FRONTEND_ORIGIN`. Provider/judge API keys are read straight from the environment.
