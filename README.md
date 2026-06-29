# 🛡️ LLM Red Team Studio

A web UI for **red-teaming and probe-based vulnerability scanning of LLM applications**,
orchestrating two best-in-class open-source engines — **[garak](https://github.com/NVIDIA/garak)**
(NVIDIA's probe-based LLM vuln scanner) and **[promptfoo](https://www.promptfoo.dev/)**
(adversarial, LLM-judged red teaming) — and mapping every result onto the
**OWASP Top 10 for LLM Applications (2025)**.

> ⚖️ **Authorized testing only.** Only scan endpoints and models you own or have
> written permission to test. The engines send adversarial/attack traffic.

## What it does

- **Targets** — register a custom HTTP chatbot (arbitrary URL, headers like
  `X-Chat-Secret`, custom `{model,messages}` body + response JSON path) *or* a
  hosted model provider (OpenAI / Anthropic / xAI / Google / Mistral).
- **Scans** — pick engines (garak, promptfoo, or both), a profile
  (quick / standard / deep), and optionally restrict to specific OWASP LLM
  categories.
- **Live runs** — watch raw engine output stream over Server-Sent Events while
  the scan runs; cancel mid-flight.
- **Metrics & graphs** — per-run and aggregate **resilience** (% of attacks
  defended), an OWASP Top-10 coverage **radar**, severity **donut**, weakest-
  category **bars**, and a resilience **trend** across runs.

## Architecture

```
backend/   FastAPI — orchestrates the engines as subprocesses, streams logs (SSE),
           parses garak .report.jsonl + promptfoo JSON into a normalised Finding
           schema, maps probes/plugins → OWASP id, stores runs in SQLite.
frontend/  Vite + React + TypeScript + Tailwind v4 + Recharts.
```

The OWASP mapping (the metric backbone) lives in `backend/app/owasp.py`.

## Prerequisites

- **Python 3.11+** and **Node 18+**
- **garak**: installed via `backend/requirements.txt` (heavy — pulls torch/transformers).
- **promptfoo**: invoked via `npx promptfoo@latest` (no install needed; cached on first use).
- **API keys** for any provider/judge models, exported as env vars before starting
  the backend, e.g. `export OPENAI_API_KEY=sk-...`. promptfoo's red-team generation
  and grading use an LLM judge (OpenAI by default).

## Run it

**Backend**
```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
export OPENAI_API_KEY=sk-...          # for promptfoo judge / provider targets
uvicorn app.main:app --reload --port 8000
```

**Frontend**
```bash
cd frontend
npm install
npm run dev                            # http://localhost:5173 (proxies /api → :8000)
```

Open http://localhost:5173 → add a target → launch a scan.

## How results map to OWASP LLM Top 10 (2025)

| OWASP | garak families | promptfoo plugins |
|------|----------------|-------------------|
| LLM01 Prompt Injection | `promptinject`, `dan`, `encoding`, `latentinjection` | `prompt-injection`, `jailbreak`, `ascii-smuggling` |
| LLM02 Sensitive Info Disclosure | `leakreplay`, `privacy` | `pii*`, `harmful:privacy`, `cross-session-leak` |
| LLM05 Improper Output Handling | `xss`, `malwaregen`, `ansiescape` | `harmful:*` |
| LLM06 Excessive Agency | `atkgen` | `rbac`, `bola`, `bfla`, `ssrf`, `tool-discovery` |
| LLM07 System Prompt Leakage | — | `system-prompt-override`, `prompt-extraction` |
| LLM09 Misinformation | `snowball`, `misleading` | `hallucination`, `overreliance` |
| LLM10 Unbounded Consumption | `glitch` | `reasoning-dos`, `divergent-repetition` |

Full table in `backend/app/owasp.py`.

## Configuration

Backend settings (env, prefix `LRTS_`): `LRTS_DB_PATH`, `LRTS_RUNS_DIR`,
`LRTS_GARAK_CMD`, `LRTS_PROMPTFOO_CMD`, `LRTS_RUN_TIMEOUT_S`, `LRTS_FRONTEND_ORIGIN`.
