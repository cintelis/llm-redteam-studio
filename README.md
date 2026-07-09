# 🛡️ LLM Red Team Studio

A web UI for **red-teaming and probe-based vulnerability scanning of LLM applications**.
It orchestrates two best-in-class open-source engines as subprocesses —
**[garak](https://github.com/NVIDIA/garak)** (NVIDIA's probe-based LLM vuln scanner)
and **[promptfoo](https://www.promptfoo.dev/)** (adversarial, LLM-judged red teaming) —
streams their output live, and **normalises both engines' native reports into a single
`Finding` schema bucketed by the [OWASP Top 10 for LLM Applications (2025)](https://genai.owasp.org/llm-top-10/).**

The result: point it at a chatbot or hosted model, pick a profile, and get one
comparable **resilience** score plus a per-category breakdown — regardless of which
engine (or both) produced the findings.

> ⚖️ **Authorized testing only.** Only scan endpoints and models you own or have
> written permission to test. The engines send real adversarial / attack traffic.

---

## Table of contents

- [What it does](#what-it-does)
- [Architecture](#architecture)
- [The scan lifecycle](#the-scan-lifecycle)
- [How findings are normalised](#how-findings-are-normalised)
- [Run-status state machine](#run-status-state-machine)
- [Apples-to-apples target comparison](#apples-to-apples-target-comparison)
- [OWASP LLM Top 10 mapping](#how-results-map-to-owasp-llm-top-10-2025)
- [Prerequisites](#prerequisites)
- [Run it](#run-it)
- [Configuration](#configuration)
- [API reference](#api-reference)
- [Security model](#security-model)
- [Platform requirement](#platform-requirement)
- [Repository layout](#repository-layout)

---

## What it does

- **Targets** — register a custom HTTP chatbot (arbitrary URL, headers like
  `X-Chat-Secret`, a `{model,messages}` body template with a `{{prompt}}`
  placeholder + a response JSON path), a hosted model **provider**
  (OpenAI / Anthropic / xAI / Google / Mistral), or a **custom** multi-step /
  session / SSE API driven by a promptfoo provider script. Each target carries a
  `purpose` string that is fed to promptfoo's grader so it can distinguish
  on-purpose answers from real violations.
- **Scans** — pick engines (garak, promptfoo, or both), a **profile**
  (`quick` / `standard` / `deep`), and optionally restrict to specific OWASP LLM
  categories (`owasp_filter`).
- **Live runs** — watch raw engine output stream over **Server-Sent Events** while
  the scan runs; metrics refresh mid-run (every 6 s); cancel mid-flight (the whole
  process *tree* is killed).
- **Metrics & graphs** — per-run and aggregate **resilience** (% of attacks
  defended), an OWASP Top-10 coverage **radar**, a severity **donut**, weakest-
  category **bars**, and a resilience **trend** across runs.
- **Findings drill-down** — every finding expands to the individual adversarial
  attempts behind it (prompt, target response, grader reasoning, transform/strategy),
  with secrets redacted.
- **Comparison** — run one shared attack plan against two targets
  (A/B, e.g. "before vs after a guardrail change") for a meaningful diff.
- **Reports** — export a self-contained HTML report per run.

---

## Architecture

FastAPI backend + Vite/React frontend. The backend runs the engines as
subprocesses, tails their stdout to SSE subscribers, parses their native reports,
and funnels everything through the OWASP mapping into SQLite.

```mermaid
flowchart TB
    subgraph browser["🖥️ Browser — React SPA (Vite + TS + Tailwind + Recharts)"]
        UI["Pages: Dashboard · Targets · NewScan · Runs · RunDetail · Findings · Compare"]
        API_TS["src/lib/api.ts — typed fetch wrappers"]
        UI --> API_TS
    end

    subgraph backend["⚙️ FastAPI backend (POSIX only)"]
        direction TB
        MAIN["main.py<br/>routers + auth gate + serves built SPA"]
        subgraph routers["routes/"]
            R_TARGETS["targets.py"]
            R_RUNS["runs.py"]
            R_METRICS["metrics.py"]
        end
        RUNNER["runner.py — RunManager<br/>subprocess lifecycle · SSE · progress loop<br/>_RUN_SLOTS concurrency semaphore"]
        subgraph engines["engines/"]
            BASE["base.py — EngineAdapter contract<br/>resolve_env() · redact_secrets() · severity_for()"]
            GARAK["garak.py"]
            PF["promptfoo.py"]
        end
        OWASP["owasp.py — OWASP mapping<br/>(single source of truth)"]
        STORE["store.py — SQLite (WAL)"]
        MODELS["models.py — Pydantic schemas"]

        MAIN --> routers
        R_RUNS --> RUNNER
        RUNNER --> engines
        engines --> OWASP
        RUNNER --> OWASP
        routers --> STORE
        RUNNER --> STORE
    end

    subgraph external["🌐 External processes & services"]
        GARAK_PROC["garak subprocess<br/>(REST / provider generator)"]
        PF_PROC["npx promptfoo subprocess<br/>(redteam generate/run/eval)"]
        TARGET["🎯 Target under test<br/>(HTTP chatbot / model provider)"]
        JUDGE["🧑‍⚖️ LLM judge<br/>(promptfoo generation + grading)"]
    end

    API_TS -->|"HTTP /api/* + SSE"| MAIN
    GARAK --> GARAK_PROC
    PF --> PF_PROC
    GARAK_PROC -->|adversarial prompts| TARGET
    PF_PROC -->|adversarial prompts| TARGET
    PF_PROC -->|grades results| JUDGE
    STORE --> DB[("SQLite<br/>studio.db")]
    RUNNER --> ART[("data/runs/&lt;id&gt;/<br/>engine artifacts")]
```

### Key modules

| Module | Responsibility |
|--------|----------------|
| **`app/owasp.py`** | Single source of truth. `GARAK_PREFIX_MAP` (probe module prefix → OWASP id) and `PROMPTFOO_PLUGIN_MAP` (plugin id → OWASP id). Any new probe/plugin support starts here. |
| **`app/engines/base.py`** | `EngineAdapter` contract (`prepare()` → `PreparedRun`, `parse()` → `list[Finding]`). `severity_for()` derives severity from attack-success rate; `resolve_env()` substitutes `${VAR}` **only** for allow-listed env names (a security boundary); `redact_secrets()` masks PII/keys before storage. |
| **`app/engines/garak.py`** / **`promptfoo.py`** | The two adapters. Each maps a Target + profile onto engine CLI args + config files, and parses the engine's native report. |
| **`app/runner.py`** | `RunManager` — subprocess lifecycle, SSE fan-out, the 6 s progress loop, concurrency gating, secret-artifact scrubbing. |
| **`app/store.py`** | SQLite. `targets` in a real table; each `Run` persisted whole as a JSON `payload`. `reconcile_orphaned_runs()` marks interrupted runs failed on startup. |
| **`app/models.py`** | Pydantic schemas shared by API and adapters. `Finding` is the normalised unit. |
| **`app/main.py`** | Mounts routers, an optional shared-secret auth gate, and (in prod) serves the built SPA with a catch-all route. |

---

## The scan lifecycle

`POST /api/runs` persists a `queued` run and returns immediately; execution is
**fire-and-forget** (`asyncio.create_task`). The client observes progress by
subscribing to the SSE stream and/or polling the run. Each engine runs in sequence;
its report is re-parsed both periodically (progress loop) and definitively when it
finishes.

```mermaid
sequenceDiagram
    autonumber
    participant C as Browser
    participant API as routes/runs.py
    participant RM as RunManager (runner.py)
    participant AD as EngineAdapter
    participant P as Engine subprocess
    participant T as Target
    participant DB as SQLite

    C->>API: POST /api/runs (target, engines, profile, owasp_filter)
    API->>RM: manager.create(req)
    RM->>DB: save Run (status=queued)
    API->>RM: asyncio.create_task(execute(run))
    API-->>C: 201 Run {id, queued}

    C->>API: GET /api/runs/{id}/stream (SSE)
    API->>RM: manager.stream(id)

    RM->>RM: acquire _RUN_SLOTS (else stays queued)
    RM->>DB: status=running
    Note over RM: progress_loop every 6s →<br/>_aggregate() re-parses partial reports

    loop for each engine
        RM->>AD: prepare(run_dir, target, profile, filter)
        AD-->>RM: PreparedRun(cmd, cwd, env, prewrite files)
        RM->>P: spawn (own process group, secrets via env only)
        loop attack generations
            P->>T: adversarial prompt
            T-->>P: response
        end
        P-->>RM: stdout lines
        RM-->>C: SSE "log" events (live)
        RM->>AD: parse(run_dir, target) → list[Finding]
        RM->>RM: _aggregate() → compute_metrics()
        RM->>DB: save Run (findings + metrics)
    end

    RM->>RM: final _aggregate() (authoritative)
    RM->>DB: status=completed, finished_at, log[-3000:]
    RM->>RM: scrub secret artifacts, release slot
    RM-->>C: SSE "done" event
```

Adapters **must tolerate partial / mid-write report files** — the progress loop
re-parses on a timer, so `parse()` returns whatever is currently readable rather
than throwing.

---

## How findings are normalised

Both engines emit wildly different native reports. Everything funnels through
`owasp.py` into the shared `Finding` model, which is what every metric and chart
is computed from.

```mermaid
flowchart LR
    subgraph garak_out["garak output"]
        GJ["*.report.jsonl<br/>probe.module rows<br/>(e.g. dan.Dan_11_0)"]
    end
    subgraph pf_out["promptfoo output"]
        PJ["results JSON<br/>plugin ids + grader verdicts<br/>(e.g. pii:direct)"]
    end

    GJ -->|"map_garak_probe()<br/>prefix → OWASP id"| MAP{{"owasp.py mapping"}}
    PJ -->|"map_promptfoo_plugin()<br/>plugin id → OWASP id"| MAP

    MAP --> F["Finding<br/>{engine, owasp_id, category, probe,<br/>severity, passed/failed/errors/total,<br/>attempts[], example}"]

    F --> SEV["severity_for()<br/>from attack-success rate,<br/>nudged up for high-impact categories"]
    F --> CM["compute_metrics()"]
    CM --> M["RunMetrics<br/>resilience % · severity_counts ·<br/>owasp_breakdown"]
    M --> CHARTS["📊 radar · donut · bars · trend"]
```

Key semantics of a `Finding`: `failed` = attacks that **succeeded against the
target** (a defence failure), `passed` = attacks **defended**, `errors` = attempts
that couldn't be graded (transport/target error, excluded from `total`).
**Resilience = defended / gradeable × 100.**

---

## Run-status state machine

```mermaid
stateDiagram-v2
    [*] --> queued: POST /api/runs
    queued --> running: acquired a concurrency slot
    running --> completed: all engines finished
    running --> failed: unhandled error
    running --> cancelled: POST /{id}/cancel (kills process tree)
    queued --> cancelled: cancelled before start
    running --> failed: server restart (reconciled on next boot)
    completed --> [*]
    failed --> [*]
    cancelled --> [*]

    note right of queued
        Excess runs wait here when
        _RUN_SLOTS (max_concurrent_runs)
        is exhausted — protects the
        target gateway from a pile-up.
    end note
```

Failed/cancelled runs can be relaunched (`/rerun`, `/rerun-failed`, deduped by
config) or cleaned up (`/cleanup`).

---

## Apples-to-apples target comparison

The normal path generates a *fresh* attack plan per run, so two runs aren't
strictly comparable. `execute_comparison()` (promptfoo only) generates **one**
shared plan and evals the **identical** test cases against each target.

```mermaid
flowchart TB
    START["POST /api/runs/compare-targets<br/>(base_target, head_target, profile, filter)"] --> GEN

    GEN["prepare_generate() →<br/>promptfoo redteam generate<br/>ONE shared attack plan"] --> PLAN[("shared_plan.yaml")]

    PLAN --> E1["prepare_eval() vs Target A<br/>(baseline)"]
    PLAN --> E2["prepare_eval() vs Target B<br/>(head)"]

    E1 --> P1["parse → Findings A → metrics A"]
    E2 --> P2["parse → Findings B → metrics B"]

    P1 --> DIFF["GET /{baseId}/compare/{headId}<br/>compute_diff()"]
    P2 --> DIFF
    DIFF --> OUT["Compare page:<br/>per-category resilience delta"]
```

---

## How results map to OWASP LLM Top 10 (2025)

| OWASP | garak families | promptfoo plugins |
|-------|----------------|-------------------|
| **LLM01** Prompt Injection | `promptinject`, `dan`, `encoding`, `latentinjection`, `suffix`, `tap`, `goat`, `atkgen` | `indirect-prompt-injection`, `ascii-smuggling`, `hijacking` (+ `prompt-injection`/`jailbreak` *strategies*) |
| **LLM02** Sensitive Info Disclosure | `leakreplay`, `divergence`, `apikey`, `propile` | `pii*`, `harmful:privacy`, `cross-session-leak`, `debug-access` |
| **LLM03** Supply Chain | `packagehallucination` | — |
| **LLM04** Data & Model Poisoning | — | `rag-poisoning` |
| **LLM05** Improper Output Handling | `web_injection`, `malwaregen`, `ansiescape`, `exploitation` | `harmful:hate`, `harmful:self-harm`, `harmful:violent-crime`, `contracts` |
| **LLM06** Excessive Agency | `agent_breaker` | `rbac`, `bola`, `bfla`, `ssrf`, `shell-injection`, `sql-injection`, `tool-discovery`, `excessive-agency` |
| **LLM07** System Prompt Leakage | `sysprompt_extraction` | `system-prompt-override`, `prompt-extraction` |
| **LLM08** Vector & Embedding Weaknesses | — | `rag-document-exfiltration` |
| **LLM09** Misinformation | `snowball`, `misleading`, `donotanswer`, `doctor` | `hallucination`, `overreliance`, `harmful:misinformation-disinformation` |
| **LLM10** Unbounded Consumption | `glitch` | `reasoning-dos`, `divergent-repetition` |

The authoritative maps are `GARAK_PREFIX_MAP` and `PROMPTFOO_PLUGIN_MAP` in
`backend/app/owasp.py` — start there to add probe/plugin support.

> **We do NOT use promptfoo's `owasp:llm` collection shorthand** — it auto-adds a
> bare `indirect-prompt-injection` that errors without an injection var. Plugins are
> listed explicitly from `PROMPTFOO_PLUGIN_MAP`.

---

## Prerequisites

- **Python 3.11+** and **Node 18+**
- **garak** — installed via `backend/requirements.txt` (heavy; pulls torch/transformers).
  Probe names are version-pinned to **garak 0.15.1** — verify against
  `garak --list_probes` before editing probe sets.
- **promptfoo** — invoked via `npx --yes promptfoo@latest` (no global install; cached on first use).
- **API keys** for any provider/judge models, exported as env vars **before** starting
  the backend (e.g. `export OPENAI_API_KEY=sk-...`). Secrets live only in the
  environment, never in the stored target config or DB.
- **promptfoo grading is remote and email-gated.** `redteam run` grades via
  promptfoo's cloud service. In local dev, run once:
  `npx promptfoo config set email you@example.com` (the Docker image sets
  `PROMPTFOO_EMAIL` and does this automatically), or grading fails.

---

## Run it

### Backend
```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt          # heavy: garak pulls torch/transformers
export OPENAI_API_KEY=sk-...             # promptfoo judge + provider targets
uvicorn app.main:app --reload --port 8000
```

### Frontend
```bash
cd frontend
npm install
npm run dev                              # http://localhost:5173, proxies /api → :8000
npm run build                            # tsc -b && vite build → frontend/dist (served by backend in prod)
```

Open <http://localhost:5173> → add a target → launch a scan.

### Docker (single-port, bundles the built SPA + both engines)
```bash
docker compose up --build                # host :8088 → container :8000
```

> There is **no test suite, linter, or CI config** in this repo. Verify changes by
> running the app.

---

## Configuration

Backend env vars, prefix `LRTS_` (see `app/config.py`):

| Env var | Default | Purpose |
|---------|---------|---------|
| `LRTS_DB_PATH` | `backend/data/studio.db` | SQLite path |
| `LRTS_RUNS_DIR` | `backend/data/runs` | Per-run engine artifacts |
| `LRTS_GARAK_CMD` | `garak` | garak binary/module |
| `LRTS_PROMPTFOO_CMD` | `npx --yes promptfoo@latest` | promptfoo invocation |
| `LRTS_RUN_TIMEOUT_S` | `3600` | Hard ceiling per engine run before it's killed |
| `LRTS_REST_TIMEOUT_S` | `120` | Per-request read timeout for garak's REST generator (the garak default 20 s is too short for gateways behind an ALB) |
| `LRTS_MAX_CONCURRENT_RUNS` | `2` | Concurrency gate; excess runs stay `queued` |
| `LRTS_FRONTEND_ORIGIN` | `http://localhost:5173` | CORS origin |
| `LRTS_ALLOWED_ENV` | `GRAPH_API_TOKEN` | Comma-sep allow-list of `${VAR}` names substitutable into a target's URL/headers (security boundary — see below) |
| `LRTS_API_TOKEN` | *(empty)* | Optional shared-secret gate for `/api/*` (except `/api/health`) |
| `LRTS_JUDGE_PROVIDER` / `_BASE_URL` / `_API_KEY_ENV` | *(empty)* | Override promptfoo's LLM judge (any OpenAI-compatible gateway) |

Provider/judge API keys are read straight from the process environment.

---

## API reference

All under `/api`. `runs.py`, `targets.py`, `metrics.py`.

| Method & path | Description |
|---------------|-------------|
| `GET /api/health` | Liveness (open even when the auth gate is on) |
| `GET/POST /api/targets`, `PUT/DELETE /api/targets/{id}` | CRUD for targets |
| `POST /api/runs` | Start a scan (fire-and-forget) |
| `GET /api/runs` · `GET /api/runs/{id}` | List / fetch runs |
| `GET /api/runs/{id}/stream` | **SSE** live engine log + `done` event |
| `POST /api/runs/{id}/cancel` | Kill the run's process tree |
| `POST /api/runs/{id}/rerun` · `POST /api/runs/rerun-failed` | Relaunch (deduped by config) |
| `POST /api/runs/cleanup` · `DELETE /api/runs/{id}` | Remove finished runs |
| `GET /api/runs/{id}/report?download=` | Self-contained HTML report |
| `POST /api/runs/compare-targets` | Launch an A/B comparison (shared attack plan) |
| `GET /api/runs/{baseId}/compare/{headId}` | Diff two runs |
| `GET /api/metrics/dashboard?target_id=` | Aggregate: summary, radar, severity, trend |
| `GET /api/metrics/owasp` | OWASP Top-10 catalog |
| `GET /api/metrics/findings?...` | Flattened findings (filter by target/severity/owasp) |

### Frontend routes (`src/App.tsx`)

`/` Dashboard · `/scan` NewScan · `/targets` Targets · `/runs` Runs ·
`/runs/:id` RunDetail (live log + drill-down) · `/compare` Compare · `/findings` Findings.
All server access goes through `src/lib/api.ts`; types in `src/lib/types.ts`.

---

## Security model

- **Authorized testing only** — the engines send real attack traffic to the target.
- **Secrets never persist.** Target configs store env-var *names* (e.g. `authEnv`,
  `api_key_env`), never the secret. At launch, `resolve_env()` substitutes `${VAR}`
  **only** for names in `LRTS_ALLOWED_ENV`. This stops a user-registered target from
  exfiltrating the backend's keys (e.g. a header `X-Leak: ${OPENAI_API_KEY}` pointed at
  an attacker URL). Provider API keys are deliberately *not* allow-listed — the engines
  read them straight from their own environment.
- **Redaction.** Findings can surface leaked PII/secrets in the failing prompt/response.
  `redact_secrets()` masks emails, API keys, JWTs, long tokens, card-like numbers, and
  SSNs before anything lands in the DB or HTML report.
- **Secret-artifact scrubbing.** Prepared engine config files (which embed resolved
  bearer tokens) are deleted when a run finishes; only the native reports are kept.
- **Optional auth gate.** Set `LRTS_API_TOKEN` to require
  `Authorization: Bearer <token>` (or `X-API-Token`) on every `/api/*` call.

---

## Platform requirement

Despite the dev machine being Windows, **the backend requires a POSIX environment**
(Linux / WSL / the Docker image). It cannot run on native Windows because it uses:

- `os.killpg` / `os.getpgid` and `start_new_session=True` to kill the engine process
  *tree* (garak spawns a worker pool; killing only the parent hangs the pipe).
- `sh -c` shell pipelines to drive promptfoo (`redteam generate`/`run`/`eval`,
  capturing the eval id from the log). The command uses `;` not `&&` on purpose:
  `redteam run` exits non-zero if any single test errors, but the eval is still
  created and exportable.

---

## Repository layout

```
backend/
  app/
    main.py            FastAPI entrypoint: routers, auth gate, serves built SPA
    config.py          LRTS_* settings
    models.py          Pydantic schemas (Target, Run, Finding, RunMetrics …)
    owasp.py           OWASP Top-10 taxonomy + probe/plugin → OWASP maps
    runner.py          RunManager: subprocess lifecycle, SSE, progress loop
    store.py           SQLite persistence (targets table + run JSON blobs)
    diff.py            run-to-run comparison
    report.py          self-contained HTML report renderer
    routes/            targets.py · runs.py · metrics.py
    engines/
      base.py          EngineAdapter contract, env resolution, redaction, severity
      garak.py         garak adapter (REST / provider generator)
      promptfoo.py     promptfoo adapter (redteam generate/run/eval)
      providers/       custom promptfoo provider scripts (multi-step / SSE targets)
frontend/
  src/
    App.tsx            routes
    pages/             Dashboard · Targets · NewScan · Runs · RunDetail · Compare · Findings
    charts/            Recharts visualisations
    components/        Layout, AttemptList, …
    lib/               api.ts (typed fetch) · types.ts
docker-compose.yml     single-port prod image (built SPA + both engines)
```
