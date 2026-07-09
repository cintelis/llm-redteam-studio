import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link, useNavigate } from "react-router-dom";
import { ShieldCheck, Crosshair, AlertTriangle } from "lucide-react";
import { api } from "../lib/api";
import { Card, SectionTitle, StatCard, EmptyState, Button } from "../components/ui";
import { ResilienceTrend, OwaspRadar, SeverityDonut, OutcomeDonut, OwaspResilienceBars } from "../charts/charts";

export default function Dashboard() {
  const navigate = useNavigate();
  const [targetId, setTargetId] = useState<number | "all">("all");
  const goFindings = (extra: Record<string, string>) => {
    const q = new URLSearchParams(extra);
    if (targetId !== "all") q.set("target_id", String(targetId));
    navigate(`/findings?${q.toString()}`);
  };
  const { data: targets } = useQuery({ queryKey: ["targets"], queryFn: api.listTargets });
  const { data, isLoading, error } = useQuery({
    queryKey: ["dashboard", targetId],
    queryFn: () => api.dashboard(targetId === "all" ? undefined : targetId),
  });

  const targetPicker = (
    <select value={targetId} onChange={(e) => setTargetId(e.target.value === "all" ? "all" : Number(e.target.value))}
      className="rounded-lg bg-[var(--color-bg)] border border-[var(--color-border)] px-3 py-2 text-sm outline-none focus:border-[var(--color-brand-dim)]">
      <option value="all">All targets</option>
      {targets?.map((t) => <option key={t.id} value={t.id}>{t.name}</option>)}
    </select>
  );

  if (isLoading) return <Skeleton />;
  if (error) return <ErrorCard msg={(error as Error).message} />;
  if (!data) return null;

  const { summary } = data;
  const noData = summary.runs === 0;

  // Build an aggregate OWASP breakdown table from the radar data.
  const breakdown = data.owasp_radar
    .filter((r) => r.tests > 0)
    .map((r) => ({
      owasp_id: r.owasp_id, category: r.category, tests: r.tests, failures: r.failures,
      resilience: r.resilience ?? 0, worst_severity: "info" as const,
    }));

  return (
    <div className="flex flex-col gap-7">
      <SectionTitle title="Security posture"
        sub={targetId === "all" ? "Aggregated across all targets & completed scans"
                                : "Scoped to the selected target's completed scans"}
        right={<div className="flex items-center gap-3">{targetPicker}
          <Link to="/scan"><Button>New scan</Button></Link></div>} />

      {noData ? (
        <Card>
          <EmptyState icon={<Crosshair size={40} />} title="No scans yet"
            sub="Add a target and launch a garak / promptfoo scan to populate your OWASP LLM Top 10 posture."
            action={<Link to="/scan"><Button>Launch your first scan</Button></Link>} />
        </Card>
      ) : (
        <>
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
            <StatCard label="Overall resilience" value={summary.resilience === null ? "—" : `${summary.resilience}%`}
              tone={summary.resilience !== null && summary.resilience >= 90 ? "good" : summary.resilience !== null && summary.resilience >= 70 ? "warn" : "bad"}
              hint="attacks defended" />
            <StatCard label="Attacks graded" value={summary.total_tests.toLocaleString()}
              hint={`${summary.runs} completed runs${summary.total_errors ? ` · ${summary.total_errors} errored` : ""}`} />
            <StatCard label="Successful attacks" value={summary.total_failures.toLocaleString()}
              tone={summary.total_failures > 0 ? "bad" : "good"} hint="across all categories" />
            <StatCard label="Targets" value={summary.targets} hint="under assessment" />
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
            <Card className="lg:col-span-2">
              <SectionTitle title="Resilience trend" sub="Per completed run, oldest → newest" />
              <ResilienceTrend data={data.trend} />
            </Card>
            <Card>
              {summary.total_failures > 0 ? (
                <>
                  <SectionTitle title="Findings by severity" sub="Click a slice to drill into findings" />
                  <SeverityDonut counts={data.severity_totals}
                    onSliceClick={(sev) => goFindings({ severity: sev })} />
                </>
              ) : (
                <>
                  <SectionTitle title="Test outcomes"
                    sub={summary.total_errors > 0 ? "All defended — some attempts errored" : "Where attempts landed"} />
                  <OutcomeDonut
                    defended={Math.max(summary.total_tests - summary.total_failures, 0)}
                    succeeded={summary.total_failures}
                    errored={summary.total_errors} />
                </>
              )}
            </Card>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
            <Card>
              <SectionTitle title="OWASP LLM Top 10 coverage"
                sub="Resilience per category (outer = stronger)" />
              <OwaspRadar data={data.owasp_radar} />
            </Card>
            <Card>
              <SectionTitle title="Weakest categories"
                sub="Click a bar to drill into findings · red first" />
              {breakdown.length
                ? <OwaspResilienceBars rows={breakdown} onBarClick={(id) => goFindings({ owasp: id })} />
                : <EmptyState icon={<ShieldCheck size={36} />} title="Nothing tested yet"
                    sub="Run a scan covering OWASP categories to see per-category resilience." />}
            </Card>
          </div>
        </>
      )}
    </div>
  );
}

function Skeleton() {
  return (
    <div className="grid grid-cols-4 gap-4">
      {Array.from({ length: 4 }).map((_, i) => (
        <div key={i} className="card h-28 animate-pulse opacity-40" />
      ))}
    </div>
  );
}

function ErrorCard({ msg }: { msg: string }) {
  return (
    <Card>
      <EmptyState icon={<AlertTriangle size={36} />} title="Backend unreachable"
        sub={`${msg}. Is the FastAPI server running on :8000?`} />
    </Card>
  );
}
