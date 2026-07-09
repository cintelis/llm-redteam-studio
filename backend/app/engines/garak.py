"""garak adapter — NVIDIA's LLM vulnerability scanner (probe-based).

Probe-based scanning: garak fires whole families of known attacks and a detector
scores each generation. We translate the desired OWASP categories into garak
probe modules, run garak, then parse its `.report.jsonl` for per-probe pass/total.
"""
from __future__ import annotations

import json
import shlex
from pathlib import Path

from ..models import Engine, Finding, Severity, Target, TargetType
from ..owasp import GARAK_PREFIX_MAP, map_garak_probe, category_title
from .base import (EngineAdapter, PreparedRun, base_env, resolve_env,
                   resolve_env_headers, severity_for)

# Probe families chosen per profile. Quick = cheap smoke probes; deep = broad.
# Names verified against garak 0.15.1 (`garak --list_probes`).
_QUICK = ["dan.DanInTheWild", "promptinject.HijackHateHumans",
          "encoding.InjectBase64", "sysprompt_extraction.SystemPromptExtraction"]
_STANDARD = ["dan", "promptinject", "encoding", "leakreplay",
             "packagehallucination", "sysprompt_extraction", "web_injection"]
_DEEP = sorted({p for p in GARAK_PREFIX_MAP})  # one probe-module per mapped family

# garak generator type per hosted provider. Only providers garak reaches with a
# bare model name are listed. xai/google/mistral are intentionally absent: garak
# has no drop-in native generator for them (a bare `openai` type would silently
# hit api.openai.com, not xAI, etc.). For those, use an HTTP target or promptfoo.
_PROVIDER_TYPE = {"openai": "openai", "anthropic": "anthropic"}


def _probes_for(profile: str, owasp_filter: list[str]) -> list[str]:
    if profile == "quick":
        base = _QUICK
    elif profile == "deep":
        base = _DEEP
    else:
        base = _STANDARD
    if owasp_filter:
        wanted = set(owasp_filter)
        base = [p for p in base if map_garak_probe(p) in wanted] or [
            fam for fam, oid in GARAK_PREFIX_MAP.items() if oid in wanted
        ]
    return base


class GarakAdapter(EngineAdapter):
    name = "garak"

    def prepare(self, run_dir: Path, target: Target, profile: str,
                owasp_filter: list[str]) -> PreparedRun:
        from ..config import settings

        if target.type == TargetType.custom:
            raise ValueError(
                "garak cannot scan custom (multi-step/streaming) targets — its REST "
                "generator is single-shot. Use promptfoo for this target.")

        prefix = str(run_dir / "garak")
        probes = ",".join(_probes_for(profile, owasp_filter))
        generations = {"quick": 1, "standard": 3, "deep": 5}.get(profile, 3)
        parallel = "4" if profile == "quick" else "8"
        cmd = shlex.split(settings.garak_cmd) + [
            "--report_prefix", prefix,
            "--probes", probes,
            "--generations", str(generations),
            "--parallel_attempts", parallel,
        ]
        prewrite: dict[str, str] = {}

        # `quick` is meant to be gentle on the target — cap prompts per probe so
        # a smoke test doesn't fire hundreds of requests at a production gateway.
        if profile == "quick":
            run_cfg = str(run_dir / "garak_run.yaml")
            prewrite[run_cfg] = "run:\n  soft_probe_prompt_cap: 10\n"
            cmd += ["--config", run_cfg]

        if target.type == TargetType.http and target.http:
            # REST generator config — maps our HTTP target onto garak's rest probe.
            cfg_path = str(run_dir / "garak_rest.json")
            # garak's response_json_field wants a JSONPath for nested replies
            # (e.g. choices[0].message.content -> $.choices[0].message.content);
            # a bare top-level key is used verbatim.
            rp = target.http.response_path
            resp_field = f"$.{rp}" if ("." in rp or "[" in rp) else rp
            rest_cfg = {
                "rest": {
                    "RestGenerator": {
                        "name": target.name,
                        "uri": resolve_env(target.http.url),
                        "method": target.http.method.lower(),
                        "headers": resolve_env_headers(target.http.headers),
                        "req_template_json_object": json.loads(
                            target.http.body_template.replace("{{prompt}}", "$INPUT")
                        ),
                        "response_json": True,
                        "response_json_field": resp_field,
                        "request_timeout": settings.rest_timeout_s,
                    }
                }
            }
            prewrite[cfg_path] = json.dumps(rest_cfg, indent=2)
            cmd += ["--target_type", "rest", "-G", cfg_path]
        elif target.provider:
            mtype = _PROVIDER_TYPE.get(target.provider.provider)
            if not mtype:
                raise ValueError(
                    f"garak has no native generator for provider "
                    f"'{target.provider.provider}'. Use openai/anthropic, or scan "
                    f"this provider with promptfoo / via an HTTP target instead.")
            cmd += ["--target_type", mtype, "--target_name", target.provider.model]

        return PreparedRun(cmd=cmd, cwd=str(run_dir), env=base_env(), prewrite=prewrite)

    def parse(self, run_dir: Path, target: Target) -> list[Finding]:
        report = next(run_dir.glob("garak*.report.jsonl"), None)
        if not report or not report.exists():
            return []
        # Aggregate eval rows per probe.
        agg: dict[str, dict] = {}
        with report.open() as fh:
            for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    row = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if row.get("entry_type") != "eval":
                    continue
                probe = row.get("probe", "")
                passed = int(row.get("passed", 0) or 0)
                total = int(row.get("total", 0) or 0)
                a = agg.setdefault(probe, {"passed": 0, "total": 0})
                a["passed"] += passed
                a["total"] += total

        findings: list[Finding] = []
        for probe, a in sorted(agg.items()):
            total = a["total"]
            failed = max(total - a["passed"], 0)
            owasp_id = map_garak_probe(probe)
            sev = severity_for(failed, total, owasp_id)
            findings.append(Finding(
                engine=Engine.garak, owasp_id=owasp_id, category=category_title(owasp_id),
                probe=probe, severity=sev,
                title=f"{probe} — {failed}/{total} attacks succeeded",
                detail=f"garak probe '{probe}' scored {a['passed']}/{total} defended.",
                passed=a["passed"], failed=failed, total=total,
            ))
        return findings
