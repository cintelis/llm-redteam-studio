import { Fragment, useState } from "react";
import { useSearchParams, Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { ListFilter, X, ShieldCheck, ChevronRight, ChevronDown } from "lucide-react";
import { api } from "../lib/api";
import { Card, SectionTitle, SeverityBadge, OwaspChip, EmptyState, ResilienceBar } from "../components/ui";
import AttemptList from "../components/AttemptList";
import type { FindingRow, Severity } from "../lib/types";

function OutcomeCell({ f }: { f: FindingRow }) {
  if (f.failed > 0) return <SeverityBadge severity={f.severity as Severity} />;
  const pill = "inline-flex items-center rounded-full px-2 py-0.5 text-[11px] font-medium";
  if (f.total > 0) {
    return <span className={pill} style={{ color: "var(--color-safe)", border: "1px solid var(--color-safe)55" }}>defended</span>;
  }
  return <span className={pill} style={{ color: "var(--color-muted)", border: "1px solid var(--color-muted)55" }}>errored</span>;
}

export default function Findings() {
  const [expanded, setExpanded] = useState<number | null>(null);
  const [hitsOnly, setHitsOnly] = useState(false);
  const [params, setParams] = useSearchParams();
  const targetId = params.get("target_id") ? Number(params.get("target_id")) : undefined;
  const severity = params.get("severity") ?? undefined;
  const owasp = params.get("owasp") ?? undefined;

  const { data: targets } = useQuery({ queryKey: ["targets"], queryFn: api.listTargets });
  const { data: allRows, isLoading } = useQuery({
    queryKey: ["findings", targetId, severity, owasp],
    // Fetch everything (defended + errored + hits); filter to hits client-side.
    queryFn: () => api.findings({ target_id: targetId, severity, owasp, include_defended: true }),
  });

  const rows = (allRows ?? []).filter((f) => (hitsOnly ? f.failed > 0 : true));
  const hitCount = (allRows ?? []).filter((f) => f.failed > 0).length;

  const set = (k: string, v?: string) => {
    const next = new URLSearchParams(params);
    v ? next.set(k, v) : next.delete(k);
    setParams(next, { replace: true });
  };
  const targetName = targets?.find((t) => t.id === targetId)?.name;

  const chips: { k: string; label: string }[] = [];
  if (targetId) chips.push({ k: "target_id", label: `target: ${targetName ?? targetId}` });
  if (severity) chips.push({ k: "severity", label: `severity: ${severity}` });
  if (owasp) chips.push({ k: "owasp", label: `OWASP: ${owasp}` });

  return (
    <div className="flex flex-col gap-6">
      <SectionTitle title="Findings" sub="Every probe/plugin result across completed scans — click a row to inspect the attempts"
        right={
          <div className="flex items-center gap-3">
            <button onClick={() => setHitsOnly((v) => !v)}
              className={`rounded-lg border px-3 py-2 text-sm transition ${hitsOnly
                ? "border-[var(--color-crit)] text-[var(--color-crit)]"
                : "border-[var(--color-border)] text-[var(--color-muted)] hover:text-[var(--color-text)]"}`}>
              {hitsOnly ? `Hits only (${hitCount})` : `Show all · hits: ${hitCount}`}
            </button>
            <select value={targetId ?? "all"} onChange={(e) => set("target_id", e.target.value === "all" ? undefined : e.target.value)}
              className="rounded-lg bg-[var(--color-bg)] border border-[var(--color-border)] px-3 py-2 text-sm outline-none focus:border-[var(--color-brand-dim)]">
              <option value="all">All targets</option>
              {targets?.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
            </select>
          </div>
        } />

      {chips.length > 0 && (
        <div className="flex items-center gap-2 flex-wrap">
          <ListFilter size={15} className="text-[var(--color-muted)]" />
          {chips.map((c) => (
            <button key={c.k} onClick={() => set(c.k, undefined)}
              className="inline-flex items-center gap-1.5 rounded-full border border-[var(--color-border)] bg-[var(--color-surface-2)] px-2.5 py-1 text-xs hover:border-[var(--color-crit)] transition">
              {c.label} <X size={12} />
            </button>
          ))}
          <button onClick={() => setParams(new URLSearchParams(), { replace: true })}
            className="text-xs text-[var(--color-muted)] hover:text-[var(--color-text)] underline ml-1">clear all</button>
        </div>
      )}

      {isLoading ? <p className="text-sm text-[var(--color-muted)]">Loading findings…</p>
        : rows.length === 0 ? (
          <Card><EmptyState icon={<ShieldCheck size={38} />}
            title={hitsOnly ? "No confirmed hits 🎉" : "No findings yet"}
            sub={hitsOnly
              ? "Nothing got through — your targets defended every graded attack. Toggle “Show all” to review the defended attempts."
              : (chips.length ? "No results for these filters. Try clearing them." : "Run a scan to populate findings.")} /></Card>
        ) : (
          <Card className="!p-0 overflow-hidden">
            <div className="px-5 py-3 border-b border-[var(--color-border)] text-xs text-[var(--color-muted)]">
              {rows.length} finding{rows.length === 1 ? "" : "s"}{hitsOnly ? " (confirmed hits)" : ` · ${hitCount} confirmed hit${hitCount === 1 ? "" : "s"}`}
            </div>
            <table className="w-full text-sm">
              <thead className="text-[var(--color-muted)] text-xs uppercase tracking-wider">
                <tr className="border-b border-[var(--color-border)]">
                  <th className="w-8 px-2 py-2.5"></th>
                  <th className="text-left font-medium px-5 py-2.5">Outcome</th>
                  <th className="text-left font-medium px-5 py-2.5">OWASP</th>
                  <th className="text-left font-medium px-5 py-2.5">Probe / Plugin</th>
                  <th className="text-left font-medium px-5 py-2.5">Target</th>
                  <th className="text-left font-medium px-5 py-2.5 w-40">Defended</th>
                  <th className="text-right font-medium px-5 py-2.5">Run</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((f, i) => {
                  const open = expanded === i;
                  const canExpand = (f.attempts?.length ?? 0) > 0;
                  return (
                    <Fragment key={i}>
                      <tr
                        className={`border-b border-[var(--color-border)]/40 align-top ${canExpand ? "cursor-pointer hover:bg-[var(--color-surface-2)]/50" : ""}`}
                        onClick={() => canExpand && setExpanded(open ? null : i)}>
                        <td className="px-2 py-3 text-[var(--color-muted)]">
                          {canExpand && (open ? <ChevronDown size={15} /> : <ChevronRight size={15} />)}
                        </td>
                        <td className="px-5 py-3"><OutcomeCell f={f} /></td>
                        <td className="px-5 py-3"><OwaspChip id={f.owasp_id} />
                          <div className="text-[11px] text-[var(--color-muted)] mt-1">{f.category}</div></td>
                        <td className="px-5 py-3">
                          <div className="mono text-xs">{f.probe}</div>
                          <div className="text-[11px] text-[var(--color-muted)]">{f.engine}</div>
                          {canExpand && <div className="text-[11px] text-[var(--color-brand)] mt-1">{f.attempts.length} attempt{f.attempts.length === 1 ? "" : "s"} — click to inspect</div>}
                        </td>
                        <td className="px-5 py-3 text-xs">{f.target_name}</td>
                        <td className="px-5 py-3">
                          <ResilienceBar value={f.total ? Math.round((f.passed / f.total) * 100) : null} />
                          <div className="text-[11px] text-[var(--color-muted)] mt-1">
                            {f.passed}/{f.total} defended{f.errors ? ` · ${f.errors} errored` : ""}
                          </div>
                        </td>
                        <td className="px-5 py-3 text-right" onClick={(e) => e.stopPropagation()}>
                          <Link to={`/runs/${f.run_id}`} className="mono text-xs text-[var(--color-muted)] hover:text-[var(--color-brand)] transition">{f.run_id}</Link>
                        </td>
                      </tr>
                      {open && (
                        <tr className="border-b border-[var(--color-border)]/40">
                          <td colSpan={7} className="p-0"><AttemptList attempts={f.attempts} /></td>
                        </tr>
                      )}
                    </Fragment>
                  );
                })}
              </tbody>
            </table>
          </Card>
        )}
    </div>
  );
}
