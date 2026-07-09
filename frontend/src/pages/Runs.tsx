import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate } from "react-router-dom";
import { History, Trash2, Ban, RotateCw } from "lucide-react";
import { api } from "../lib/api";
import { Card, SectionTitle, StatusPill, EmptyState, Button, OwaspChip, ResilienceBar } from "../components/ui";

export default function Runs() {
  const navigate = useNavigate();
  const qc = useQueryClient();
  const { data: runs } = useQuery({
    queryKey: ["runs"], queryFn: api.listRuns,
    refetchInterval: (q) =>
      (q.state.data ?? []).some((r) => r.status === "running" || r.status === "queued") ? 2500 : false,
  });

  const invalidate = () => qc.invalidateQueries({ queryKey: ["runs"] });
  const del = useMutation({ mutationFn: api.deleteRun, onSuccess: invalidate });
  const cancel = useMutation({ mutationFn: api.cancelRun, onSuccess: invalidate });
  const cleanup = useMutation({ mutationFn: () => api.cleanupRuns(["cancelled", "failed"]), onSuccess: invalidate });
  const rerun = useMutation({ mutationFn: api.rerunRun, onSuccess: invalidate });
  const rerunFailed = useMutation({ mutationFn: api.rerunFailed, onSuccess: invalidate });

  const failedish = (runs ?? []).filter((r) => r.status === "cancelled" || r.status === "failed").length;

  if (runs && runs.length === 0) {
    return <Card><EmptyState icon={<History size={38} />} title="No runs yet"
      sub="Launched scans appear here with their live status and results."
      action={<Link to="/scan"><Button>Launch scan</Button></Link>} /></Card>;
  }

  return (
    <div className="flex flex-col gap-6">
      <SectionTitle title="Runs" sub="Scan history"
        right={failedish > 0 ? (
          <div className="flex items-center gap-2">
            <Button variant="ghost" disabled={rerunFailed.isPending}
              onClick={() => { if (confirm(`Re-run ${failedish} failed/cancelled scan(s) with their original config?`)) rerunFailed.mutate(); }}>
              <span className="flex items-center gap-1.5"><RotateCw size={14} /> Re-run failed ({failedish})</span>
            </Button>
            <Button variant="ghost" disabled={cleanup.isPending}
              onClick={() => { if (confirm(`Delete ${failedish} cancelled/failed run(s)?`)) cleanup.mutate(); }}>
              <span className="flex items-center gap-1.5"><Trash2 size={14} /> Clear ({failedish})</span>
            </Button>
          </div>
        ) : undefined} />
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
              <th className="px-3 py-3 w-10"></th>
            </tr>
          </thead>
          <tbody>
            {runs?.map((r) => {
              const active = r.status === "running" || r.status === "queued";
              return (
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
                  <td className="px-3 py-3 text-right whitespace-nowrap" onClick={(e) => e.stopPropagation()}>
                    {active ? (
                      <button title="Cancel" onClick={() => cancel.mutate(r.id)}
                        className="text-[var(--color-muted)] hover:text-[var(--color-high)] transition"><Ban size={15} /></button>
                    ) : (
                      <span className="inline-flex items-center gap-3">
                        <button title="Re-run with same config" disabled={rerun.isPending}
                          onClick={() => rerun.mutate(r.id, { onSuccess: (nr) => navigate(`/runs/${nr.id}`) })}
                          className="text-[var(--color-muted)] hover:text-[var(--color-brand)] transition"><RotateCw size={15} /></button>
                        <button title="Delete run" onClick={() => del.mutate(r.id)}
                          className="text-[var(--color-muted)] hover:text-[var(--color-crit)] transition"><Trash2 size={15} /></button>
                      </span>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </Card>
    </div>
  );
}
