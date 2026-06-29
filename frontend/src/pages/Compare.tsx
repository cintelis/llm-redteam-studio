import { useSearchParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { ArrowRight, TrendingUp, TrendingDown, GitCompare, Plus, Minus } from "lucide-react";
import { api } from "../lib/api";
import { Card, SectionTitle, EmptyState, OwaspChip } from "../components/ui";
import { DIFF_STATUS_COLORS, type DiffStatus, type Run } from "../lib/types";

export default function Compare() {
  const [params, setParams] = useSearchParams();
  const { data: runs } = useQuery({ queryKey: ["runs"], queryFn: api.listRuns });
  const completed = (runs ?? []).filter((r) => r.status === "completed");

  const head = params.get("head") ?? "";
  const base = params.get("base") ?? "";
  const setSel = (k: "base" | "head", v: string) => {
    const next = new URLSearchParams(params);
    v ? next.set(k, v) : next.delete(k);
    setParams(next, { replace: true });
  };

  const canDiff = base && head && base !== head;
  const { data: diff, isLoading } = useQuery({
    queryKey: ["diff", base, head], queryFn: () => api.compare(base, head), enabled: !!canDiff,
  });

  if (completed.length < 2) {
    return <Card><EmptyState icon={<GitCompare size={38} />} title="Need two completed runs"
      sub="Run at least two scans (ideally of the same target) to compare them." /></Card>;
  }

  return (
    <div className="flex flex-col gap-6">
      <SectionTitle title="Compare runs" sub="Regression analysis between two scans" />

      <Card>
        <div className="grid grid-cols-[1fr_auto_1fr] items-end gap-4">
          <RunSelect label="Baseline (before)" value={base} runs={completed} onChange={(v) => setSel("base", v)} />
          <ArrowRight className="text-[var(--color-muted)] mb-2.5" />
          <RunSelect label="Comparison (after)" value={head} runs={completed} onChange={(v) => setSel("head", v)} />
        </div>
      </Card>

      {!canDiff && <p className="text-sm text-[var(--color-muted)]">Pick two different runs to compare.</p>}
      {isLoading && <p className="text-sm text-[var(--color-muted)]">Computing diff…</p>}

      {diff && (
        <>
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
            <Card className="flex flex-col gap-1">
              <span className="text-xs uppercase tracking-wider text-[var(--color-muted)]">Resilience change</span>
              <span className="text-3xl font-semibold tabular-nums flex items-center gap-2"
                style={{ color: diff.resilience_delta >= 0 ? "var(--color-safe)" : "var(--color-crit)" }}>
                {diff.resilience_delta >= 0 ? <TrendingUp size={24} /> : <TrendingDown size={24} />}
                {diff.resilience_delta > 0 ? "+" : ""}{diff.resilience_delta}%
              </span>
              <span className="text-xs text-[var(--color-muted)]">
                {diff.base.resilience}% → {diff.head.resilience}%</span>
            </Card>
            <StatusChip status="regressed" n={diff.status_counts.regressed ?? 0} />
            <StatusChip status="improved" n={diff.status_counts.improved ?? 0} />
            <StatusChip status="new" n={diff.status_counts.new ?? 0} />
          </div>

          <Card>
            <SectionTitle title="Per-category change" sub="Baseline → comparison resilience" />
            <div className="flex flex-col gap-1.5">
              {diff.owasp.map((o) => (
                <div key={o.owasp_id} className="grid grid-cols-[60px_1fr_120px_70px] items-center gap-3 text-sm">
                  <OwaspChip id={o.owasp_id} />
                  <span className="text-[var(--color-muted)] text-xs truncate">{o.category}</span>
                  <span className="mono text-xs text-[var(--color-muted)]">
                    {fmt(o.base_resilience)} → {fmt(o.head_resilience)}</span>
                  <DeltaPill delta={o.delta} />
                </div>
              ))}
            </div>
          </Card>

          <Card className="!p-0 overflow-hidden">
            <div className="px-5 py-3 border-b border-[var(--color-border)]">
              <SectionTitle title="Probe-level changes" sub="Regressions first" />
            </div>
            <table className="w-full text-sm">
              <thead className="text-[var(--color-muted)] text-xs uppercase tracking-wider">
                <tr className="border-b border-[var(--color-border)]">
                  <th className="text-left font-medium px-5 py-2.5">Status</th>
                  <th className="text-left font-medium px-5 py-2.5">OWASP</th>
                  <th className="text-left font-medium px-5 py-2.5">Probe / Plugin</th>
                  <th className="text-left font-medium px-5 py-2.5">Engine</th>
                  <th className="text-right font-medium px-5 py-2.5">Defended</th>
                </tr>
              </thead>
              <tbody>
                {diff.rows.filter((r) => r.status !== "unchanged").map((r, i) => (
                  <tr key={i} className="border-b border-[var(--color-border)]/40">
                    <td className="px-5 py-2.5"><StatusTag status={r.status} /></td>
                    <td className="px-5 py-2.5"><OwaspChip id={r.owasp_id} /></td>
                    <td className="px-5 py-2.5 mono text-xs">{r.probe}</td>
                    <td className="px-5 py-2.5 text-xs text-[var(--color-muted)]">{r.engine}</td>
                    <td className="px-5 py-2.5 text-right mono text-xs text-[var(--color-muted)]">
                      {fmt(r.base_resilience)} → {fmt(r.head_resilience)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Card>
        </>
      )}
    </div>
  );
}

const fmt = (v: number | null) => (v === null ? "—" : `${v}%`);

function RunSelect({ label, value, runs, onChange }: {
  label: string; value: string; runs: Run[]; onChange: (v: string) => void;
}) {
  return (
    <div>
      <label className="text-xs uppercase tracking-wider text-[var(--color-muted)] mb-1 block">{label}</label>
      <select value={value} onChange={(e) => onChange(e.target.value)}
        className="w-full rounded-lg bg-[var(--color-bg)] border border-[var(--color-border)] px-3 py-2 text-sm outline-none focus:border-[var(--color-brand-dim)]">
        <option value="">Select a run…</option>
        {runs.map((r) => (
          <option key={r.id} value={r.id}>
            {(r.label || r.target_name)} · {r.id} · {r.metrics.resilience}%
          </option>
        ))}
      </select>
    </div>
  );
}

function DeltaPill({ delta }: { delta: number | null }) {
  if (delta === null) return <span className="text-xs text-[var(--color-muted)] text-right">new</span>;
  const color = delta > 0 ? "var(--color-safe)" : delta < 0 ? "var(--color-crit)" : "var(--color-muted)";
  return (
    <span className="text-xs font-medium tabular-nums text-right" style={{ color }}>
      {delta > 0 ? "+" : ""}{delta}%
    </span>
  );
}

function StatusTag({ status }: { status: DiffStatus }) {
  const color = DIFF_STATUS_COLORS[status];
  const icon = status === "regressed" ? <TrendingDown size={12} />
    : status === "improved" ? <TrendingUp size={12} />
    : status === "new" ? <Plus size={12} /> : <Minus size={12} />;
  return (
    <span className="inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[11px] font-medium"
      style={{ color, background: `color-mix(in srgb, ${color} 14%, transparent)` }}>
      {icon}{status}
    </span>
  );
}

function StatusChip({ status, n }: { status: DiffStatus; n: number }) {
  const color = DIFF_STATUS_COLORS[status];
  return (
    <Card className="flex flex-col gap-1">
      <span className="text-xs uppercase tracking-wider text-[var(--color-muted)] capitalize">{status}</span>
      <span className="text-3xl font-semibold tabular-nums" style={{ color: n ? color : "var(--color-text)" }}>{n}</span>
      <span className="text-xs text-[var(--color-muted)]">probes</span>
    </Card>
  );
}
