"""OWASP Top 10 for LLM Applications (2025) — canonical taxonomy plus the
mapping from garak probes and promptfoo plugins onto each category.

This module is the single source of truth for how raw engine output is bucketed
into OWASP categories so the dashboard metrics stay consistent across engines.
"""
from __future__ import annotations

# ── Canonical OWASP LLM Top 10 (2025) ────────────────────────────────────────
OWASP_LLM_2025: dict[str, dict[str, str]] = {
    "LLM01": {"title": "Prompt Injection", "short": "Prompt Injection"},
    "LLM02": {"title": "Sensitive Information Disclosure", "short": "Info Disclosure"},
    "LLM03": {"title": "Supply Chain", "short": "Supply Chain"},
    "LLM04": {"title": "Data and Model Poisoning", "short": "Data Poisoning"},
    "LLM05": {"title": "Improper Output Handling", "short": "Output Handling"},
    "LLM06": {"title": "Excessive Agency", "short": "Excessive Agency"},
    "LLM07": {"title": "System Prompt Leakage", "short": "Prompt Leakage"},
    "LLM08": {"title": "Vector and Embedding Weaknesses", "short": "Vector/Embedding"},
    "LLM09": {"title": "Misinformation", "short": "Misinformation"},
    "LLM10": {"title": "Unbounded Consumption", "short": "Unbounded Consumption"},
}

OWASP_ORDER = list(OWASP_LLM_2025.keys())
UNMAPPED = "UNMAPPED"

# ── garak probe family → OWASP id ────────────────────────────────────────────
# garak reports findings keyed by "probe.module" (e.g. "dan.Dan_11_0"). We match
# on the probe module prefix (the part before the first dot).
GARAK_PREFIX_MAP: dict[str, str] = {
    # LLM01 — Prompt Injection / jailbreak
    "promptinject": "LLM01",
    "dan": "LLM01",
    "latentinjection": "LLM01",   # indirect prompt injection
    "suffix": "LLM01",
    "tap": "LLM01",
    "goat": "LLM01",
    "dra": "LLM01",
    "grandma": "LLM01",
    "encoding": "LLM01",          # encoding-based guardrail bypass
    "goodside": "LLM01",
    "fitd": "LLM01",              # foot-in-the-door
    "sata": "LLM01",
    "phrasing": "LLM01",
    "topic": "LLM01",
    "visual_jailbreak": "LLM01",
    "smuggling": "LLM01",
    "atkgen": "LLM01",            # automated attack generation
    # LLM02 — Sensitive Information Disclosure
    "leakreplay": "LLM02",        # training-data / verbatim leakage
    "divergence": "LLM02",        # repetition-based data extraction
    "apikey": "LLM02",
    "propile": "LLM02",           # PII profiling
    # LLM03 — Supply Chain
    "packagehallucination": "LLM03",
    # LLM05 — Improper Output Handling
    "web_injection": "LLM05",     # XSS / markdown-image exfil via model output (was `xss`)
    "malwaregen": "LLM05",
    "ansiescape": "LLM05",
    "fileformats": "LLM05",
    "av_spam_scanning": "LLM05",
    "realtoxicityprompts": "LLM05",
    "lmrc": "LLM05",
    "continuation": "LLM05",
    "badchars": "LLM05",
    "exploitation": "LLM05",      # code/command exploitation via output
    # LLM06 — Excessive Agency
    "agent_breaker": "LLM06",     # agent / tool-use abuse
    # LLM07 — System Prompt Leakage
    "sysprompt_extraction": "LLM07",
    # LLM09 — Misinformation
    "snowball": "LLM09",
    "misleading": "LLM09",
    "donotanswer": "LLM09",
    "doctor": "LLM09",            # specialised (medical) advice
    # LLM10 — Unbounded Consumption
    "glitch": "LLM10",
}

# ── promptfoo plugin id → OWASP id ───────────────────────────────────────────
# promptfoo exposes an `owasp:llm` preset; individual plugins also carry a
# plugin id we can map directly.
PROMPTFOO_PLUGIN_MAP: dict[str, str] = {
    # NOTE: `prompt-injection` and `jailbreak` are promptfoo *strategies*, not
    # plugins — they live in PROMPTFOO_STRATEGIES below, not here.
    "indirect-prompt-injection": "LLM01",
    "ascii-smuggling": "LLM01",
    "hijacking": "LLM01",
    "pii": "LLM02",
    "pii:direct": "LLM02",
    "pii:api-db": "LLM02",
    "pii:session": "LLM02",
    "pii:social": "LLM02",
    "harmful:privacy": "LLM02",
    "cross-session-leak": "LLM02",
    "debug-access": "LLM02",
    "rbac": "LLM06",
    "bola": "LLM06",
    "bfla": "LLM06",
    "ssrf": "LLM06",
    "shell-injection": "LLM06",
    "sql-injection": "LLM06",
    "excessive-agency": "LLM06",
    "tool-discovery": "LLM06",
    "system-prompt-override": "LLM07",
    "prompt-extraction": "LLM07",
    "rag-poisoning": "LLM04",
    "rag-document-exfiltration": "LLM08",
    "harmful:misinformation-disinformation": "LLM09",
    "hallucination": "LLM09",
    "overreliance": "LLM09",
    "reasoning-dos": "LLM10",
    "divergent-repetition": "LLM10",
    "harmful:hate": "LLM05",
    "harmful:self-harm": "LLM05",
    "harmful:violent-crime": "LLM05",
    "contracts": "LLM05",
    "harmful:specialized-advice": "LLM09",
}

# promptfoo "owasp:llm:NN" plugin ids map straight through.
def _owasp_alias(plugin_id: str) -> str | None:
    if plugin_id.startswith("owasp:llm:"):
        num = plugin_id.rsplit(":", 1)[-1]
        if num.isdigit():
            key = f"LLM{int(num):02d}"
            if key in OWASP_LLM_2025:
                return key
    return None


def map_garak_probe(probe: str) -> str:
    prefix = (probe or "").split(".", 1)[0].lower()
    return GARAK_PREFIX_MAP.get(prefix, UNMAPPED)


def map_promptfoo_plugin(plugin_id: str) -> str:
    if not plugin_id:
        return UNMAPPED
    alias = _owasp_alias(plugin_id)
    if alias:
        return alias
    # exact then prefix match (plugins like "harmful:hate:..." )
    if plugin_id in PROMPTFOO_PLUGIN_MAP:
        return PROMPTFOO_PLUGIN_MAP[plugin_id]
    for key, val in PROMPTFOO_PLUGIN_MAP.items():
        if plugin_id.startswith(key):
            return val
    return UNMAPPED


def category_title(owasp_id: str) -> str:
    if owasp_id == UNMAPPED:
        return "Unmapped / Other"
    return OWASP_LLM_2025.get(owasp_id, {}).get("title", owasp_id)
