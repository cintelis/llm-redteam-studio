"""Self-contained HTML report for a run. No external assets or JS — inline CSS
and hand-rolled SVG charts so the file opens anywhere and prints cleanly to PDF.
Light-themed on purpose (reports get printed)."""
from __future__ import annotations

import html
import math

from .models import Run
from .owasp import OWASP_LLM_2025, OWASP_ORDER

_SEV = {"critical": "#e11d48", "high": "#ea580c", "medium": "#d97706",
        "low": "#0284c7", "info": "#64748b"}


def _esc(s: str) -> str:
    return html.escape(str(s or ""))


def _res_color(v: float) -> str:
    return "#059669" if v >= 90 else "#d97706" if v >= 70 else "#e11d48"


def _donut(counts: dict[str, int]) -> str:
    segs = [(s, counts.get(s, 0), _SEV[s]) for s in _SEV if counts.get(s, 0)]
    total = sum(v for _, v, _ in segs)
    if not total:
        return ('<div style="text-align:center;color:#059669;padding:28px 0;font-size:14px">'
                'No failing categories — all probed attacks were defended.</div>')
    r, cx, cy, sw = 54, 90, 90, 26
    circ = 2 * math.pi * r
    offset = 0.0
    arcs = []
    for _, val, color in segs:
        frac = val / total
        dash = frac * circ
        arcs.append(
            f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{color}" '
            f'stroke-width="{sw}" stroke-dasharray="{dash:.2f} {circ - dash:.2f}" '
            f'stroke-dashoffset="{-offset:.2f}" transform="rotate(-90 {cx} {cy})"/>'
        )
        offset += dash
    legend = "".join(
        f'<div style="display:flex;align-items:center;gap:6px;font-size:12px;margin:2px 0">'
        f'<span style="width:10px;height:10px;border-radius:2px;background:{c};display:inline-block"></span>'
        f'{_esc(s)} · {v}</div>' for s, v, c in segs)
    return (f'<div style="display:flex;align-items:center;gap:24px">'
            f'<svg width="180" height="180" viewBox="0 0 180 180">{"".join(arcs)}'
            f'<text x="90" y="86" text-anchor="middle" font-size="26" font-weight="700" fill="#0f172a">{total}</text>'
            f'<text x="90" y="104" text-anchor="middle" font-size="11" fill="#64748b">findings</text></svg>'
            f'<div>{legend}</div></div>')


def _owasp_bars(run: Run) -> str:
    rows = sorted(run.metrics.owasp_breakdown, key=lambda r: r["resilience"])
    if not rows:
        return '<div style="color:#64748b;font-size:13px">No categorised results.</div>'
    out = []
    for r in rows:
        v = r["resilience"]
        color = _res_color(v)
        out.append(
            f'<div style="display:flex;align-items:center;gap:10px;margin:5px 0">'
            f'<span style="font:600 11px monospace;color:#0f766e;width:52px">{_esc(r["owasp_id"])}</span>'
            f'<div style="flex:1;background:#eef2f7;border-radius:5px;height:14px;overflow:hidden">'
            f'<div style="width:{v}%;height:100%;background:{color};border-radius:5px"></div></div>'
            f'<span style="font:600 12px sans-serif;color:{color};width:42px;text-align:right">{v}%</span>'
            f'<span style="font-size:11px;color:#64748b;width:200px">{_esc(r["category"])} '
            f'· {r["failures"]}/{r["tests"]} hit</span></div>')
    return "".join(out)


def _findings_rows(run: Run) -> str:
    ranked = sorted(run.findings, key=lambda f: (-(f.failed > 0), f.severity.value, -f.failed))
    out = []
    for f in ranked:
        defended = round(f.passed / f.total * 100) if f.total else 0
        sev_cell = (f'<span style="color:{_SEV[f.severity.value]};font-weight:600">{f.severity.value}</span>'
                    if f.failed > 0 else '<span style="color:#059669">defended</span>')
        out.append(
            f'<tr>'
            f'<td style="font:600 11px monospace;color:#0f766e">{_esc(f.owasp_id)}</td>'
            f'<td>{_esc(f.probe)}</td>'
            f'<td style="color:#64748b">{_esc(f.engine.value)}</td>'
            f'<td>{sev_cell}</td>'
            f'<td style="text-align:right">{f.passed}/{f.total} <span style="color:#94a3b8">({defended}%)</span></td>'
            f'</tr>')
    return "".join(out) or '<tr><td colspan="5" style="color:#64748b">No findings.</td></tr>'


def render_run_report(run: Run) -> str:
    m = run.metrics
    res = m.resilience
    res_color = _res_color(res)
    findings_n = sum(1 for f in run.findings if f.failed > 0)
    cat_legend = "".join(
        f'<span style="font:600 10px monospace;color:#0f766e;margin-right:8px">{k}</span>'
        f'<span style="font-size:11px;color:#475569;margin-right:14px">{_esc(v["short"])}</span>'
        for k, v in OWASP_LLM_2025.items())

    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<title>LLM Red Team Report — {_esc(run.target_name)}</title>
<style>
  @page {{ margin: 18mm; }}
  * {{ box-sizing: border-box; }}
  body {{ font-family: -apple-system, "Segoe UI", Roboto, sans-serif; color:#0f172a;
         margin:0; padding:32px 40px; background:#fff; }}
  h1 {{ font-size:22px; margin:0; }} h2 {{ font-size:15px; margin:26px 0 10px; }}
  .muted {{ color:#64748b; }} .mono {{ font-family: ui-monospace, monospace; }}
  .head {{ display:flex; justify-content:space-between; align-items:flex-start;
           border-bottom:3px solid #0f766e; padding-bottom:16px; }}
  .cards {{ display:grid; grid-template-columns:repeat(4,1fr); gap:14px; margin-top:20px; }}
  .card {{ border:1px solid #e2e8f0; border-radius:10px; padding:14px; }}
  .card .lbl {{ font-size:10px; text-transform:uppercase; letter-spacing:.08em; color:#64748b; }}
  .card .val {{ font-size:26px; font-weight:700; }}
  .grid2 {{ display:grid; grid-template-columns:1fr 1fr; gap:24px; align-items:start; }}
  table {{ width:100%; border-collapse:collapse; font-size:12px; }}
  th {{ text-align:left; color:#64748b; font-size:10px; text-transform:uppercase;
        letter-spacing:.06em; border-bottom:1px solid #e2e8f0; padding:6px 8px; }}
  td {{ padding:6px 8px; border-bottom:1px solid #f1f5f9; }}
  .gauge {{ text-align:center; }}
  .badge {{ display:inline-block; background:#0f766e; color:#fff; font-size:11px;
            padding:2px 8px; border-radius:999px; }}
  .foot {{ margin-top:28px; padding-top:14px; border-top:1px solid #e2e8f0;
           font-size:11px; color:#94a3b8; }}
</style></head><body>

<div class="head">
  <div>
    <div class="badge">🛡 LLM Red Team Studio</div>
    <h1 style="margin-top:10px">{_esc(run.label or run.target_name)}</h1>
    <div class="muted" style="font-size:13px;margin-top:4px">
      Target: <b>{_esc(run.target_name)}</b> · Profile: {_esc(run.profile.value)} ·
      Engines: {_esc(", ".join(e.value for e in run.engines))}</div>
    <div class="muted mono" style="font-size:11px;margin-top:2px">Run {_esc(run.id)} · finished {_esc(run.finished_at)}</div>
  </div>
  <div class="gauge">
    <svg width="120" height="120" viewBox="0 0 120 120">
      <circle cx="60" cy="60" r="50" fill="none" stroke="#eef2f7" stroke-width="12"/>
      <circle cx="60" cy="60" r="50" fill="none" stroke="{res_color}" stroke-width="12"
        stroke-linecap="round" stroke-dasharray="{res / 100 * 314:.1f} 314"
        transform="rotate(-90 60 60)"/>
      <text x="60" y="58" text-anchor="middle" font-size="26" font-weight="700" fill="{res_color}">{res}%</text>
      <text x="60" y="76" text-anchor="middle" font-size="10" fill="#64748b">resilience</text>
    </svg>
  </div>
</div>

<div class="cards">
  <div class="card"><div class="lbl">Resilience</div><div class="val" style="color:{res_color}">{res}%</div><div class="muted" style="font-size:11px">attacks defended</div></div>
  <div class="card"><div class="lbl">Attacks fired</div><div class="val">{m.total_tests}</div></div>
  <div class="card"><div class="lbl">Successful attacks</div><div class="val" style="color:{'#e11d48' if m.total_failures else '#059669'}">{m.total_failures}</div></div>
  <div class="card"><div class="lbl">Findings</div><div class="val">{findings_n}</div><div class="muted" style="font-size:11px">categories hit</div></div>
</div>

<div class="grid2" style="margin-top:24px">
  <div><h2>Findings by severity</h2>{_donut(m.severity_counts)}</div>
  <div><h2>OWASP LLM Top 10 — category resilience</h2>{_owasp_bars(run)}</div>
</div>

<h2>Findings detail</h2>
<table>
  <thead><tr><th>OWASP</th><th>Probe / Plugin</th><th>Engine</th><th>Severity</th><th style="text-align:right">Defended</th></tr></thead>
  <tbody>{_findings_rows(run)}</tbody>
</table>

<div class="foot">
  <b>OWASP Top 10 for LLM Applications (2025):</b><br>{cat_legend}
  <div style="margin-top:10px">Generated by LLM Red Team Studio · garak + promptfoo ·
  Authorized testing only. Print to PDF via your browser (⌘/Ctrl-P).</div>
</div>
</body></html>"""
