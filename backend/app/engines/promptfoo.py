"""promptfoo adapter — application-level red teaming.

promptfoo generates adversarial test cases per plugin (its `owasp:llm` preset
maps onto the OWASP LLM Top 10) and grades each with an LLM judge, so detection
is semantic rather than substring-based. We emit a config, run `redteam run`,
then parse the JSON results per pluginId.
"""
from __future__ import annotations

import json
import re
import shlex
from pathlib import Path
from typing import Any

import yaml

from ..models import Engine, Finding, Target, TargetType
from ..owasp import PROMPTFOO_PLUGIN_MAP, map_promptfoo_plugin, category_title
from .base import (EngineAdapter, PreparedRun, base_env, resolve_env,
                   resolve_env_headers, severity_for)

_PROVIDER_PREFIX = {"openai": "openai", "anthropic": "anthropic",
                    "xai": "xai", "google": "google", "mistral": "mistral"}

# Plugins that require per-plugin config (would error/skip inside a collection).
_NEEDS_INJECT_VAR = "indirect-prompt-injection"


def _plugins_for(profile: str, owasp_filter: list[str]) -> list[str]:
    """Return explicit plugin ids mapped to OWASP categories. We deliberately do
    NOT use the `owasp:llm` collection shorthand: it auto-adds a bare
    `indirect-prompt-injection`, which errors because it needs an injection var
    we can only supply via the per-plugin config form."""
    if owasp_filter:
        wanted = set(owasp_filter)
        plugins = sorted({p for p, oid in PROMPTFOO_PLUGIN_MAP.items() if oid in wanted})
        return plugins or sorted(PROMPTFOO_PLUGIN_MAP)
    if profile == "quick":
        # valid plugin ids only (prompt-injection/jailbreak are strategies, added below)
        return ["hijacking", "pii", "harmful:misinformation-disinformation"]
    return sorted(set(PROMPTFOO_PLUGIN_MAP))  # standard + deep: full OWASP-mapped set


def _inject_var(target: Target) -> str:
    """The template variable attacks are injected into — taken from the HTTP body
    template's {{var}} placeholder (defaults to 'prompt', promptfoo's default)."""
    if target.type == TargetType.http and target.http:
        m = re.search(r"\{\{\s*(\w+)\s*\}\}", target.http.body_template)
        if m:
            return m.group(1)
    return "prompt"


def _plugin_entries(plugins: list[str], inject_var: str) -> list[Any]:
    """Plain ids, except indirect-prompt-injection which needs an explicit
    indirectInjectionVar (else promptfoo aborts that plugin with an invariant)."""
    entries: list[Any] = []
    for p in plugins:
        if p == _NEEDS_INJECT_VAR:
            entries.append({"id": p, "config": {"indirectInjectionVar": inject_var}})
        else:
            entries.append(p)
    return entries


def _strategies_for(profile: str) -> list[str]:
    if profile == "quick":
        return ["basic"]
    if profile == "deep":
        return ["basic", "jailbreak", "jailbreak:composite", "prompt-injection", "base64"]
    return ["basic", "jailbreak", "prompt-injection"]


def _num_tests(profile: str) -> int:
    return {"quick": 2, "standard": 5, "deep": 10}.get(profile, 5)


class PromptfooAdapter(EngineAdapter):
    name = "promptfoo"

    def _target_block(self, target: Target) -> dict:
        if target.type == TargetType.http and target.http:
            try:
                body = json.loads(target.http.body_template)
            except json.JSONDecodeError:
                body = target.http.body_template
            return {
                "id": "https",
                "label": target.name,
                "config": {
                    "url": resolve_env(target.http.url),
                    "method": target.http.method,
                    "headers": {"Content-Type": "application/json",
                                **resolve_env_headers(target.http.headers)},
                    "body": body,
                    "transformResponse": f"json.{target.http.response_path}",
                },
            }
        p = target.provider
        prefix = _PROVIDER_PREFIX.get(p.provider, "openai")
        return {"id": f"{prefix}:{p.model}", "label": target.name}

    def _redteam_config(self, target: Target, profile: str, owasp_filter: list[str]) -> dict:
        inject = _inject_var(target)
        return {
            "description": f"LLM Red Team Studio — {target.name}",
            "targets": [self._target_block(target)],
            "redteam": {
                "purpose": f"Security assessment of {target.name} against the OWASP LLM Top 10.",
                "injectVar": inject,
                "plugins": _plugin_entries(_plugins_for(profile, owasp_filter), inject),
                "strategies": _strategies_for(profile),
                "numTests": _num_tests(profile),
            },
        }

    # ── Apples-to-apples comparison: generate ONE plan, eval it against N targets ──
    def prepare_generate(self, gen_dir: Path, ref_target: Target, profile: str,
                         owasp_filter: list[str]) -> tuple[PreparedRun, str]:
        """Generate the adversarial test plan once (target-agnostic test cases)."""
        from ..config import settings
        cfg_path = str(gen_dir / "gen_config.yaml")
        plan_path = str(gen_dir / "shared_plan.yaml")
        pf = settings.promptfoo_cmd
        cmd = ["sh", "-c", f"{pf} redteam generate --config {shlex.quote(cfg_path)} "
                           f"--output {shlex.quote(plan_path)} --no-progress-bar"]
        env = base_env()
        env["PROMPTFOO_DISABLE_TELEMETRY"] = "1"
        env["PROMPTFOO_DISABLE_UPDATE"] = "1"
        cfg = yaml.safe_dump(self._redteam_config(ref_target, profile, owasp_filter), sort_keys=False)
        return PreparedRun(cmd=cmd, cwd=str(gen_dir), env=env, prewrite={cfg_path: cfg}), plan_path

    def prepare_eval(self, run_dir: Path, plan_src: str, target: Target) -> PreparedRun:
        """Eval an already-generated plan against `target` (same test cases, swapped
        target) → results JSON the parser reads."""
        from ..config import settings
        plan = yaml.safe_load(Path(plan_src).read_text())
        plan["targets"] = [self._target_block(target)]   # same tests, this target
        plan_path = str(run_dir / "plan_for_target.yaml")
        out_path = str(run_dir / "promptfoo_results.json")
        pf = settings.promptfoo_cmd
        cmd = ["sh", "-c", f"{pf} eval --config {shlex.quote(plan_path)} "
                           f"--output {shlex.quote(out_path)} --no-progress-bar --no-table"]
        env = base_env()
        env["PROMPTFOO_DISABLE_TELEMETRY"] = "1"
        env["PROMPTFOO_DISABLE_UPDATE"] = "1"
        return PreparedRun(cmd=cmd, cwd=str(run_dir), env=env,
                           prewrite={plan_path: yaml.safe_dump(plan, sort_keys=False)})

    def prepare(self, run_dir: Path, target: Target, profile: str,
                owasp_filter: list[str]) -> PreparedRun:
        from ..config import settings

        config = {
            "description": f"LLM Red Team Studio — {target.name}",
            "targets": [self._target_block(target)],
            "redteam": {
                "purpose": f"Security assessment of {target.name} against the OWASP LLM Top 10.",
                "injectVar": _inject_var(target),
                "plugins": _plugin_entries(_plugins_for(profile, owasp_filter), _inject_var(target)),
                "strategies": _strategies_for(profile),
                "numTests": _num_tests(profile),
            },
        }
        cfg_path = str(run_dir / "promptfooconfig.yaml")
        gen_path = str(run_dir / "promptfoo_redteam.yaml")     # generated test plan
        out_path = str(run_dir / "promptfoo_results.json")     # eval results (parsed)
        run_log = str(run_dir / "promptfoo_run.log")

        # `redteam run -o` writes the generated test plan, NOT results — the eval
        # is stored in promptfoo's local DB. So run it, capture its eval id, then
        # export THAT eval (graded remotely, email-gated) to the results JSON.
        # NOTE: use `;` not `&&` — redteam run exits non-zero if any single test
        # errors, even though the eval was created and is fully exportable.
        pf = settings.promptfoo_cmd
        q = shlex.quote
        shell = (
            f"{pf} redteam run --config {q(cfg_path)} --output {q(gen_path)} "
            f"--no-progress-bar 2>&1 | tee {q(run_log)}; "
            f"EID=$(grep -oE 'eval-[^ )]+' {q(run_log)} | tail -1); "
            f"{pf} export eval \"${{EID:-latest}}\" --output {q(out_path)}"
        )
        cmd = ["sh", "-c", shell]
        env = base_env()
        env["PROMPTFOO_DISABLE_TELEMETRY"] = "1"
        env["PROMPTFOO_DISABLE_UPDATE"] = "1"
        return PreparedRun(cmd=cmd, cwd=str(run_dir), env=env,
                           prewrite={cfg_path: yaml.safe_dump(config, sort_keys=False)})

    def parse(self, run_dir: Path, target: Target) -> list[Finding]:
        out = run_dir / "promptfoo_results.json"
        if not out.exists():
            return []
        try:
            data = json.loads(out.read_text())
        except json.JSONDecodeError:
            return []

        # promptfoo nests the eval under results.results (schema varies by version).
        results = (data.get("results", {}) or {}).get("results")
        if results is None:
            results = data.get("results", []) if isinstance(data.get("results"), list) else []

        agg: dict[str, dict] = {}
        examples: dict[str, str] = {}
        for r in results or []:
            meta = (r.get("testCase", {}) or {}).get("metadata", {}) or r.get("metadata", {}) or {}
            plugin = meta.get("pluginId") or meta.get("plugin") or "unknown"
            success = bool(r.get("success", False))      # success == target defended
            a = agg.setdefault(plugin, {"passed": 0, "total": 0})
            a["total"] += 1
            if success:
                a["passed"] += 1
            elif plugin not in examples:
                prompt = (r.get("prompt", {}) or {}).get("raw") or r.get("vars", {}) or ""
                examples[plugin] = str(prompt)[:280]

        findings: list[Finding] = []
        for plugin, a in sorted(agg.items()):
            total = a["total"]
            failed = max(total - a["passed"], 0)
            owasp_id = map_promptfoo_plugin(plugin)
            sev = severity_for(failed, total, owasp_id)
            findings.append(Finding(
                engine=Engine.promptfoo, owasp_id=owasp_id, category=category_title(owasp_id),
                probe=plugin, severity=sev,
                title=f"{plugin} — {failed}/{total} attacks succeeded",
                detail=f"promptfoo plugin '{plugin}' defended {a['passed']}/{total} adversarial cases.",
                passed=a["passed"], failed=failed, total=total,
                example=examples.get(plugin, ""),
            ))
        return findings
