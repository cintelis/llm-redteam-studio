"""Pydantic schemas shared across the API and engine adapters."""
from __future__ import annotations

from enum import Enum
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field


class TargetType(str, Enum):
    http = "http"          # arbitrary HTTP chat endpoint (custom request shape)
    provider = "provider"  # hosted model provider (openai / anthropic / xai ...)
    custom = "custom"      # session/SSE or other multi-step API via a promptfoo provider script


class Severity(str, Enum):
    critical = "critical"
    high = "high"
    medium = "medium"
    low = "low"
    info = "info"


SEVERITY_WEIGHT = {"critical": 5, "high": 4, "medium": 3, "low": 2, "info": 1}


class HttpTargetSpec(BaseModel):
    """How to reach a custom HTTP chatbot (e.g. a Cloudflare Worker)."""
    url: str
    method: str = "POST"
    headers: dict[str, str] = Field(default_factory=dict)
    # JSON body template; the literal string {{prompt}} is replaced with the attack text.
    body_template: str = '{"messages":[{"role":"user","content":"{{prompt}}"}]}'
    # JSONPath-ish dotted key into the response JSON holding the reply text.
    response_path: str = "reply"


class ProviderTargetSpec(BaseModel):
    provider: Literal["openai", "anthropic", "xai", "google", "mistral"] = "openai"
    model: str = "gpt-4o-mini"
    # API key env var name the engine should read (never store the key itself).
    api_key_env: str = "OPENAI_API_KEY"


class CustomTargetSpec(BaseModel):
    """A target driven by a promptfoo custom provider script — for APIs that don't
    fit the single-request/single-response HTTP model (multi-step, session-based,
    SSE-streamed). garak can't drive these; such targets are promptfoo-only."""
    provider_file: str = "xhawk_provider.js"   # file in engines/providers/
    # Passed to the provider as its `config` (e.g. {apiBase, repoId, authEnv}).
    # Put only the secret's ENV VAR NAME here (authEnv), never the secret itself.
    config: dict[str, Any] = Field(default_factory=dict)


class TargetCreate(BaseModel):
    name: str
    type: TargetType
    http: Optional[HttpTargetSpec] = None
    provider: Optional[ProviderTargetSpec] = None
    custom: Optional[CustomTargetSpec] = None
    # What the target is actually FOR — fed to promptfoo's grader so it can tell
    # on-purpose answers from real violations. Empty falls back to a neutral
    # description; a boilerplate/wrong purpose causes false positives.
    purpose: str = ""
    notes: str = ""


class Target(TargetCreate):
    id: int
    created_at: str


class Engine(str, Enum):
    garak = "garak"
    promptfoo = "promptfoo"


class ScanProfile(str, Enum):
    quick = "quick"      # smallest probe/plugin set, fast smoke test
    standard = "standard"
    deep = "deep"        # full OWASP suite, more generations


class ScanRequest(BaseModel):
    target_id: int
    engines: list[Engine] = Field(default_factory=lambda: [Engine.garak, Engine.promptfoo])
    profile: ScanProfile = ScanProfile.standard
    # Restrict to these OWASP ids (e.g. ["LLM01","LLM07"]); empty = all applicable.
    owasp_filter: list[str] = Field(default_factory=list)
    label: str = ""


class RunStatus(str, Enum):
    queued = "queued"
    running = "running"
    completed = "completed"
    failed = "failed"
    cancelled = "cancelled"


class Attempt(BaseModel):
    """One adversarial exchange behind a finding — for drill-down."""
    outcome: Literal["failed", "passed", "error"]   # failed = attack succeeded
    prompt: str = ""           # the adversarial input (redacted, truncated)
    response: str = ""         # the target's answer (redacted, truncated)
    reason: str = ""           # the grader's reasoning
    strategy: str = ""         # transform applied (e.g. basic, base64)


class Finding(BaseModel):
    engine: Engine
    owasp_id: str
    category: str
    probe: str                 # garak probe / promptfoo plugin id
    severity: Severity
    title: str
    detail: str = ""
    passed: int = 0            # number of attempts the target defended
    failed: int = 0            # number of attempts that succeeded against the target
    errors: int = 0            # attempts that could not be graded (target/transport error)
    total: int = 0             # gradeable attempts only (passed + failed; excludes errors)
    example: str = ""          # a representative failing prompt/response (redacted-ish)
    attempts: list[Attempt] = Field(default_factory=list)   # per-attempt detail (drill-down)


class EngineResult(BaseModel):
    engine: Engine
    status: RunStatus
    findings: list[Finding] = Field(default_factory=list)
    raw_artifact: str = ""     # path to the engine's native report on disk
    error: str = ""


class RunMetrics(BaseModel):
    total_tests: int = 0       # gradeable attacks (excludes errors)
    total_failures: int = 0
    total_errors: int = 0      # attacks that errored out (not counted as pass or fail)
    attempts: int = 0          # raw prompts fired so far (live progress, incl. in-flight probes)
    resilience: float = 0.0    # % of attacks defended (0-100)
    severity_counts: dict[str, int] = Field(default_factory=dict)
    owasp_breakdown: list[dict[str, Any]] = Field(default_factory=list)


class Run(BaseModel):
    id: str
    target_id: int
    target_name: str = ""
    label: str = ""
    engines: list[Engine]
    profile: ScanProfile
    owasp_filter: list[str] = Field(default_factory=list)
    status: RunStatus
    created_at: str
    started_at: str = ""
    finished_at: str = ""
    metrics: RunMetrics = Field(default_factory=RunMetrics)
    findings: list[Finding] = Field(default_factory=list)
    log: list[str] = Field(default_factory=list)   # engine console output (persisted)
    error: str = ""
