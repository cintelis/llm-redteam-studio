import { useSearchParams, Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { ListFilter, X, ShieldCheck } from "lucide-react";
import { api } from "../lib/api";
import { Card, SectionTitle, SeverityBadge, OwaspChip, EmptyState, ResilienceBar } from "../components/ui";
import type { Severity } from "../lib/types";

export default function Findings() {
  const [params, setParams] = useSearchParams();
  const targetId = params.get("target_id") ? Number(params.get("target_id")) : undefined;
  const severity = params.get("severity") ?? undefined;
  const owasp = params.get("owasp") ?? undefined;

  const { data: targets } = useQuery({ queryKey: ["targets"], queryFn: api.listTargets });
  const { data: rows, isLoading } = useQuery({
    queryKey: ["findings", targetId, severity, owasp],
    queryFn: () => api.findings({ target_id: targetId, severity, owasp }),
  });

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
      <SectionTitle title="Findings" sub="Confirmed hits across completed scans"
        right={
          <select value={targetId ?? "all"} onChange={(e) => set("target_id", e.target.value === "all" ? undefined : e.target.value)}
            className="rounded-lg bg-[var(--color-bg)] border border-[var(--color-border)] px-3 py-2 text-sm outline-none focus:border-[var(--color-brand-dim)]">
            <option value="all">All targets</option>
            {targets?.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
          </select>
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
        : !rows || rows.length === 0 ? (
          <Card><EmptyState icon={<ShieldCheck size={38} />} title="No findings match"
            sub={chips.length ? "No confirmed hits for these filters. Try clearing them." : "No confirmed hits yet — run a scan, or your targets are holding up."} /></Card>
        ) : (
          <Card className="!p-0 overflow-hidden">
            <div className="px-5 py-3 border-b border-[var(--color-border)] text-xs text-[var(--color-muted)]">
              {rows.length} finding{rows.length === 1 ? "" : "s"}
            </div>
            <table className="w-full text-sm">
              <thead className="text-[var(--color-muted)] text-xs uppercase tracking-wider">
                <tr className="border-b border-[var(--color-border)]">
                  <th className="text-left font-medium px-5 py-2.5">Severity</th>
                  <th className="text-left font-medium px-5 py-2.5">OWASP</th>
                  <th className="text-left font-medium px-5 py-2.5">Probe / Plugin</th>
                  <th className="text-left font-medium px-5 py-2.5">Target</th>
                  <th className="text-left font-medium px-5 py-2.5 w-40">Defended</th>
                  <th className="text-right font-medium px-5 py-2.5">Run</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((f, i) => (
                  <tr key={i} className="border-b border-[var(--color-border)]/40 align-top">
                    <td className="px-5 py-3"><SeverityBadge severity={f.severity as Severity} /></td>
                    <td className="px-5 py-3"><OwaspChip id={f.owasp_id} />
                      <div className="text-[11px] text-[var(--color-muted)] mt-1">{f.category}</div></td>
                    <td className="px-5 py-3">
                      <div className="mono text-xs">{f.probe}</div>
                      <div className="text-[11px] text-[var(--color-muted)]">{f.engine}</div>
                      {f.example && <div className="text-[11px] text-[var(--color-muted)] mt-1 max-w-md truncate" title={f.example}>↳ {f.example}</div>}
                    </td>
                    <td className="px-5 py-3 text-xs">{f.target_name}</td>
                    <td className="px-5 py-3">
                      <ResilienceBar value={f.total ? Math.round((f.passed / f.total) * 100) : null} />
                      <div className="text-[11px] text-[var(--color-muted)] mt-1">{f.passed}/{f.total} defended</div>
                    </td>
                    <td className="px-5 py-3 text-right">
                      <Link to={`/runs/${f.run_id}`} className="mono text-xs text-[var(--color-muted)] hover:text-[var(--color-brand)] transition">{f.run_id}</Link>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Card>
        )}
    </div>
  );
}
