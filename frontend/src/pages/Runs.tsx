import { useQuery } from "@tanstack/react-query";
import { Link, useNavigate } from "react-router-dom";
import { History } from "lucide-react";
import { api } from "../lib/api";
import { Card, SectionTitle, StatusPill, EmptyState, Button, OwaspChip, ResilienceBar } from "../components/ui";

export default function Runs() {
  const navigate = useNavigate();
  const { data: runs } = useQuery({
    queryKey: ["runs"], queryFn: api.listRuns,
    refetchInterval: (q) =>
      (q.state.data ?? []).some((r) => r.status === "running" || r.status === "queued") ? 2500 : false,
  });

  if (runs && runs.length === 0) {
    return <Card><EmptyState icon={<History size={38} />} title="No runs yet"
      sub="Launched scans appear here with their live status and results."
      action={<Link to="/scan"><Button>Launch scan</Button></Link>} /></Card>;
  }

  return (
    <div className="flex flex-col gap-6">
      <SectionTitle title="Runs" sub="Scan history" />
      <Card className="!p-0 overflow-hidden">
        <table className="w-full text-sm">
          <thead className="text-[var(--color-muted)] text-xs uppercase tracking-wider">
            <tr className="border-b border-[var(--color-border)]">
              <th className="text-left font-medium px-5 py-3">Run</th>
              <th className="text-left font-medium px-5 py-3">Target</th>
              <th className="text-left font-medium px-5 py-3">Engines</th>
              <th className="text-left font-medium px-5 py-3">Status</th>
              <th className="text-left font-medium px-5 py-3 w-44">Resilience</th>
              <th className="text-right font-medium px-5 py-3">When</th>
            </tr>
          </thead>
          <tbody>
            {runs?.map((r) => (
              <tr key={r.id} onClick={() => navigate(`/runs/${r.id}`)}
                className="border-b border-[var(--color-border)]/50 hover:bg-[var(--color-surface-2)]/50 transition cursor-pointer">
                <td className="px-5 py-3">
                  <Link to={`/runs/${r.id}`} onClick={(e) => e.stopPropagation()}
                    className="hover:text-[var(--color-brand)] transition">
                    <span className="mono text-xs">{r.id}</span>
                    {r.label && <span className="block text-xs text-[var(--color-muted)]">{r.label}</span>}
                  </Link>
                </td>
                <td className="px-5 py-3">{r.target_name}</td>
                <td className="px-5 py-3"><div className="flex gap-1">{r.engines.map((e) => <OwaspChip key={e} id={e} />)}</div></td>
                <td className="px-5 py-3"><StatusPill status={r.status} /></td>
                <td className="px-5 py-3">
                  {r.status === "completed" ? <ResilienceBar value={r.metrics.resilience} />
                    : <span className="text-xs text-[var(--color-muted)]">—</span>}
                </td>
                <td className="px-5 py-3 text-right text-xs text-[var(--color-muted)]">
                  {new Date(r.created_at).toLocaleString()}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </div>
  );
}
