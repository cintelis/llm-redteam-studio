import { Fragment, useEffect, useRef, useState } from "react";
import { useParams, Link, useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { Terminal, ChevronLeft, Ban, FileDown, GitCompare, ChevronRight, ChevronDown, RotateCw } from "lucide-react";
import { api } from "../lib/api";
import {
  Card, SectionTitle, StatCard, StatusPill, SeverityBadge, OwaspChip, Button, ResilienceBar,
} from "../components/ui";
import AttemptList from "../components/AttemptList";
import { OwaspRadar, SeverityDonut, OwaspResilienceBars } from "../charts/charts";
import type { Dashboard, Finding } from "../lib/types";
import { SEVERITY_ORDER } from "../lib/types";

export default function RunDetail() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const [log, setLog] = useState<string[]>([]);
  const [rerunning, setRerunning] = useState(false);
  const logRef = useRef<HTMLDivElement>(null);

  const { data: run } = useQuery({
    queryKey: ["run", id], queryFn: () => api.getRun(id!), enabled: !!id,
    refetchInterval: (q) =>
      ["running", "queued"].includes(q.state.data?.status ?? "") ? 2000 : false,
  });

  const active = run?.status === "running" || run?.status === "queued";

  // Stream engine logs over SSE while the run is active.
  useEffect(() => {
    if (!id || !active) return;
    const es = new EventSource(`/api/runs/${id}/stream`);
    es.addEventListener("log", (e) => setLog((l) => [...l, (e as MessageEvent).data]));
    es.addEventListener("done", () => es.close());
    es.onerror = () => es.close();
    return () => es.close();
  }, [id, active]);

  useEffect(() => { logRef.current?.scrollTo(0, logRef.current.scrollHeight); }, [log]);

  if (!run) return <div className="text-sm text-[var(--color-muted)]">Loading run…</div>;

  const m = run.metrics;
  // Live SSE lines while active; fall back to the persisted log for finished runs.
  const shownLog = log.length ? log : run.log ?? [];
  const radarData: Dashboard["owasp_radar"] = m.owasp_breakdown.map((r) => ({
    owasp_id: r.owasp_id, short: r.owasp_id, category: r.category,
    tests: r.tests, failures: r.failures, resilience: r.resilience,
  }));

  return (
    <div className="flex flex-col gap-6">
      <Link to="/runs" className="flex items-center gap-1 text-sm text-[var(--color-muted)] hover:text-[var(--color-text)] w-fit">
        <ChevronLeft size={15} /> All runs
      </Link>

      <div className="flex items-start justify-between flex-wrap gap-3">
        <div>
          <div className="flex items-center gap-3">
            <h1 className="text-xl font-semibold">{run.label || run.target_name}</h1>
            <StatusPill status={run.status} />
          </div>
          <div className="flex items-center gap-2 mt-1.5 text-xs text-[var(--color-muted)]">
            <span className="mono">{run.id}</span> · {run.profile} ·
            {run.engines.map((e) => <OwaspChip key={e} id={e} />)}
            {run.owasp_filter.map((f) => <OwaspChip key={f} id={f} />)}
          </div>
        </div>
        <div className="flex items-center gap-2">
          {active && <Button variant="danger" onClick={() => api.cancelRun(run.id)}>
            <span className="flex items-center gap-1.5"><Ban size={15} /> Cancel</span></Button>}
          {!active && (
            <Button variant="ghost" disabled={rerunning}
              onClick={async () => {
                setRerunning(true);
                try { const nr = await api.rerunRun(run.id); navigate(`/runs/${nr.id}`); }
                finally { setRerunning(false); }
              }}>
              <span className="flex items-center gap-1.5"><RotateCw size={15} /> {rerunning ? "Starting…" : "Re-run"}</span>
            </Button>
          )}
          {run.status === "completed" && (
            <>
              <Link to={`/compare?head=${run.id}`}>
                <Button variant="ghost"><span className="flex items-center gap-1.5"><GitCompare size={15} /> Compare</span></Button>
              </Link>
              <a href={api.reportUrl(run.id)} target="_blank" rel="noreferrer">
                <Button variant="ghost"><span className="flex items-center gap-1.5"><FileDown size={15} /> Report</span></Button>
              </a>
            </>
          )}
        </div>
      </div>

      {run.error && <Card className="border-[var(--color-crit)]/40">
        <div className="text-sm text-[var(--color-crit)]">{run.error}</div></Card>}

      {/* Metrics */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <StatCard label="Resilience" value={m.total_tests > 0 ? `${m.resilience}%` : "—"}
          tone={m.resilience >= 90 ? "good" : m.resilience >= 70 ? "warn" : "bad"}
          hint={active ? "attacks defended · live" : "attacks defended"} />
        <StatCard label="Attacks fired" value={Math.max(m.total_tests, m.attempts)}
          hint={active && m.attempts > m.total_tests ? "in flight · live" : undefined} />
        <StatCard label="Successful attacks" value={m.total_failures}
          tone={m.total_failures > 0 ? "bad" : "good"} />
        <StatCard label="Findings" value={run.findings.filter((f) => f.failed > 0).length}
          hint="categories with hits" />
      </div>

      {/* Engine console — live (SSE) while active, persisted log afterwards */}
      {(active || shownLog.length > 0) && (
        <Card className="!p-0 overflow-hidden">
          <div className="flex items-center gap-2 px-4 py-2.5 border-b border-[var(--color-border)] text-xs text-[var(--color-muted)]">
            <Terminal size={14} /> Engine output
            {active
              ? <span className="text-[var(--color-brand)] animate-pulse ml-1">● live</span>
              : <span className="ml-1 opacity-60">(saved)</span>}
          </div>
          <div ref={logRef} className="mono text-xs leading-relaxed p-4 max-h-80 overflow-auto whitespace-pre-wrap">
            {shownLog.length ? shownLog.map((l, i) => <div key={i} className="text-[var(--color-muted)]">{l}</div>)
              : <span className="text-[var(--color-muted)]">Waiting for engine output…</span>}
          </div>
        </Card>
      )}

      {(m.total_tests > 0 || run.status === "completed") && (
        <>
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            <Card>
              <SectionTitle title="OWASP coverage" sub="Resilience per category" />
              {radarData.length ? <OwaspRadar data={radarData} />
                : <p className="text-sm text-[var(--color-muted)] py-10 text-center">No categorised results.</p>}
            </Card>
            <Card>
              <SectionTitle title="Severity" />
              <SeverityDonut counts={m.severity_counts} />
            </Card>
          </div>

          {m.owasp_breakdown.length > 0 && (
            <Card>
              <SectionTitle title="Category resilience" sub="Lowest first" />
              <OwaspResilienceBars rows={m.owasp_breakdown} />
            </Card>
          )}

          <FindingsTable findings={run.findings} />
        </>
      )}
    </div>
  );
}

function FindingsTable({ findings }: { findings: Finding[] }) {
  const [expanded, setExpanded] = useState<number | null>(null);
  const ranked = [...findings].sort((a, b) =>
    (b.failed > 0 ? 1 : 0) - (a.failed > 0 ? 1 : 0) ||
    SEVERITY_ORDER.indexOf(a.severity) - SEVERITY_ORDER.indexOf(b.severity) ||
    b.failed - a.failed);

  if (!findings.length) {
    return <Card><p className="text-sm text-[var(--color-muted)] text-center py-6">
      No findings parsed. Check the engine output above.</p></Card>;
  }

  return (
    <Card className="!p-0 overflow-hidden">
      <div className="px-5 py-3 border-b border-[var(--color-border)]">
        <SectionTitle title="Findings" sub={`${ranked.length} probe/plugin results — click a row to inspect attempts`} />
      </div>
      <table className="w-full text-sm">
        <thead className="text-[var(--color-muted)] text-xs uppercase tracking-wider">
          <tr className="border-b border-[var(--color-border)]">
            <th className="w-8 px-2 py-2.5"></th>
            <th className="text-left font-medium px-5 py-2.5">OWASP</th>
            <th className="text-left font-medium px-5 py-2.5">Probe / Plugin</th>
            <th className="text-left font-medium px-5 py-2.5">Engine</th>
            <th className="text-left font-medium px-5 py-2.5">Severity</th>
            <th className="text-left font-medium px-5 py-2.5 w-40">Defended</th>
          </tr>
        </thead>
        <tbody>
          {ranked.map((f, i) => {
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
                  <td className="px-5 py-3"><OwaspChip id={f.owasp_id} /><div className="text-[11px] text-[var(--color-muted)] mt-1">{f.category}</div></td>
                  <td className="px-5 py-3">
                    <div className="mono text-xs">{f.probe}</div>
                    {canExpand && <div className="text-[11px] text-[var(--color-brand)] mt-1">{f.attempts.length} attempt{f.attempts.length === 1 ? "" : "s"}</div>}
                  </td>
                  <td className="px-5 py-3 text-xs text-[var(--color-muted)]">{f.engine}</td>
                  <td className="px-5 py-3">{f.failed > 0 ? <SeverityBadge severity={f.severity} /> : <span className="text-xs text-[var(--color-safe)]">defended</span>}</td>
                  <td className="px-5 py-3">
                    <ResilienceBar value={f.total ? Math.round((f.passed / f.total) * 100) : null} />
                    <div className="text-[11px] text-[var(--color-muted)] mt-1">
                      {f.passed}/{f.total} defended{f.errors ? ` · ${f.errors} errored` : ""}
                    </div>
                  </td>
                </tr>
                {open && (
                  <tr className="border-b border-[var(--color-border)]/40">
                    <td colSpan={6} className="p-0"><AttemptList attempts={f.attempts} /></td>
                  </tr>
                )}
              </Fragment>
            );
          })}
        </tbody>
      </table>
    </Card>
  );
}
