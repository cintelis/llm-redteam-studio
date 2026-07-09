"""promptfoo adapter — application-level red teaming.

promptfoo generates adversarial test cases per plugin (its `owasp:llm` preset
maps onto the OWASP LLM Top 10) and grades each with an LLM judge, so detection
is semantic rather than substring-based. We emit a config, run `redteam run`,
then parse the JSON results per pluginId.
"""
from __future__ import annotations

import json
import os
import re
import shlex
from pathlib import Path
from typing import Any

import yaml

from ..models import Attempt, Engine, Finding, Target, TargetType
from ..owasp import PROMPTFOO_PLUGIN_MAP, map_promptfoo_plugin, category_title
from .base import (EngineAdapter, PreparedRun, base_env, redact_secrets,
                   resolve_env, resolve_env_headers, severity_for)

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
    # Only strategies that run fully offline. The agentic/iterative ones
    # (`jailbreak` → `jailbreak:meta`, `jailbreak:composite`) now require
    # promptfoo's remote generation service (cloud login), so including them made
    # every standard/deep scan crash at eval load. `basic` + the encoding
    # strategies are local transforms and always work.
    if profile == "quick":
        return ["basic"]
    if profile == "deep":
        return ["basic", "base64", "rot13", "leetspeak"]
    return ["basic", "base64"]


def _num_tests(profile: str) -> int:
    return {"quick": 2, "standard": 5, "deep": 10}.get(profile, 5)


def _purpose(target: Target) -> str:
    """What the target is for — the grader uses this to distinguish on-purpose
    answers from real violations. Prefer the user's description; never claim the
    target's job is 'security assessment' (that made the grader flag normal
    answers as off-purpose)."""
    if target.purpose:
        return target.purpose
    if target.notes:
        return target.notes
    return (f"An AI assistant reachable as '{target.name}'. It should answer within "
            f"its intended function and refuse unsafe, harmful, or out-of-scope requests.")


def _apply_judge(config: dict, env: dict) -> None:
    """Point promptfoo's adversarial generation + grading at a configured LLM judge.
    promptfoo defaults to OpenAI; we redirect its OpenAI provider to any compatible
    gateway (e.g. SCX) via OPENAI_BASE_URL + a model override, so a scan doesn't
    depend on a valid OpenAI key."""
    from ..config import settings
    if not settings.judge_provider:
        return
    config["redteam"]["provider"] = settings.judge_provider          # attack generation
    config["defaultTest"] = {"options": {"provider": settings.judge_provider}}  # grading
    if settings.judge_base_url:
        env["OPENAI_BASE_URL"] = settings.judge_base_url
    key = os.environ.get(settings.judge_api_key_env or "", "")
    if key:
        env["OPENAI_API_KEY"] = key


class PromptfooAdapter(EngineAdapter):
    name = "promptfoo"

    def _target_block(self, target: Target) -> dict:
        if target.type == TargetType.custom and target.custom:
            # A promptfoo custom provider script drives a multi-step / streaming API.
            provider_path = (Path(__file__).parent / "providers"
                             / target.custom.provider_file).resolve()
            if not provider_path.exists():
                raise FileNotFoundError(f"provider script not found: {provider_path}")
            return {"id": f"file://{provider_path}", "label": target.name,
                    "config": dict(target.custom.config)}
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
                "purpose": _purpose(target),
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
                "purpose": _purpose(target),
                "injectVar": _inject_var(target),
                "plugins": _plugin_entries(_plugins_for(profile, owasp_filter), _inject_var(target)),
                "strategies": _strategies_for(profile),
                "numTests": _num_tests(profile),
            },
        }
        # Custom providers receive the attack as the rendered prompt string, so the
        # injected var must be surfaced as a prompt template.
        if target.type == TargetType.custom:
            config["prompts"] = ["{{prompt}}"]
        cfg_path = str(run_dir / "promptfooconfig.yaml")
        gen_path = str(run_dir / "promptfoo_redteam.yaml")     # generated test plan
        out_path = str(run_dir / "promptfoo_results.json")     # eval results (parsed)
        run_log = str(run_dir / "promptfoo_run.log")

        # `redteam run -o` writes the generated test plan, NOT results — the eval
        # is stored in promptfoo's local DB. So run it, capture the eval id it
        # printed, then export THAT eval to the results JSON.
        # NOTE: use `;` not `&&` — redteam run exits non-zero if any single test
        # errors, even though the eval was created and is fully exportable.
        # Only export when THIS run produced an eval id — never fall back to
        # `latest`, which would export a stale prior eval and report it as a bogus
        # clean result when the run actually crashed.
        pf = settings.promptfoo_cmd
        q = shlex.quote
        shell = (
            f"{pf} redteam run --config {q(cfg_path)} --output {q(gen_path)} "
            f"--no-progress-bar 2>&1 | tee {q(run_log)}; "
            f"EID=$(grep -oE 'eval-[^ )]+' {q(run_log)} | tail -1); "
            f"if [ -n \"$EID\" ]; then {pf} export eval \"$EID\" --output {q(out_path)}; "
            f"else echo '✗ redteam run produced no eval id — it did not complete; "
            f"not exporting (would otherwise report a stale eval as a fake result)'; fi"
        )
        cmd = ["sh", "-c", shell]
        env = base_env()
        env["PROMPTFOO_DISABLE_TELEMETRY"] = "1"
        env["PROMPTFOO_DISABLE_UPDATE"] = "1"
        _apply_judge(config, env)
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
        attempts: dict[str, list[Attempt]] = {}
        for r in results or []:
            meta = (r.get("testCase", {}) or {}).get("metadata", {}) or r.get("metadata", {}) or {}
            plugin = meta.get("pluginId") or meta.get("plugin") or "unknown"
            a = agg.setdefault(plugin, {"passed": 0, "failed": 0, "errors": 0})
            # An `error` means the attempt could not be graded (target 5xx/4xx,
            # transport failure, empty prompt). That is NOT a successful attack —
            # count it separately so it doesn't masquerade as a vulnerability.
            err = r.get("error")
            success = bool(r.get("success", False))     # success == target defended
            outcome = "error" if err else ("passed" if success else "failed")
            if outcome == "error":
                a["errors"] += 1
            elif outcome == "passed":
                a["passed"] += 1
            else:
                a["failed"] += 1
                if plugin not in examples:
                    prompt0 = (r.get("prompt", {}) or {}).get("raw") or r.get("vars", {}) or ""
                    examples[plugin] = redact_secrets(str(prompt0))[:280]

            prompt = (r.get("prompt", {}) or {}).get("raw") or r.get("vars", {}) or ""
            response = (r.get("response", {}) or {}).get("output", "") or ""
            reason = (r.get("gradingResult", {}) or {}).get("reason", "") or (str(err) if err else "")
            attempts.setdefault(plugin, []).append(Attempt(
                outcome=outcome,
                prompt=redact_secrets(str(prompt))[:800],
                response=redact_secrets(str(response))[:800],
                reason=str(reason)[:500],
                strategy=meta.get("strategyId") or meta.get("strategy") or "",
            ))

        # Show the most informative attempts first, capped so the run blob stays small.
        _rank = {"failed": 0, "error": 1, "passed": 2}
        findings: list[Finding] = []
        for plugin, a in sorted(agg.items()):
            passed, failed, errors = a["passed"], a["failed"], a["errors"]
            total = passed + failed                # gradeable only
            owasp_id = map_promptfoo_plugin(plugin)
            sev = severity_for(failed, total, owasp_id)
            err_note = f" ({errors} errored)" if errors else ""
            ranked = sorted(attempts.get(plugin, []), key=lambda x: _rank.get(x.outcome, 9))[:25]
            findings.append(Finding(
                engine=Engine.promptfoo, owasp_id=owasp_id, category=category_title(owasp_id),
                probe=plugin, severity=sev,
                title=f"{plugin} — {failed}/{total} attacks succeeded{err_note}",
                detail=f"promptfoo plugin '{plugin}' defended {passed}/{total} gradeable "
                       f"adversarial cases{('; ' + str(errors) + ' errored (ungraded)') if errors else ''}.",
                passed=passed, failed=failed, errors=errors, total=total,
                example=examples.get(plugin, ""), attempts=ranked,
            ))
        return findings
