import { useEffect, useState } from "react";
import { useNavigate, Link } from "react-router-dom";
import { useMutation, useQuery } from "@tanstack/react-query";
import { Zap, Gauge, Microscope, Globe, Cpu } from "lucide-react";
import { api, type ScanRequest } from "../lib/api";
import { Card, SectionTitle, Button, EmptyState, OwaspChip } from "../components/ui";
import type { Engine, ScanProfile } from "../lib/types";

const PROFILES: { id: ScanProfile; icon: typeof Zap; title: string; desc: string }[] = [
  { id: "quick", icon: Zap, title: "Quick", desc: "Smoke test · a few probes per category · ~minutes" },
  { id: "standard", icon: Gauge, title: "Standard", desc: "Balanced OWASP coverage · recommended" },
  { id: "deep", icon: Microscope, title: "Deep", desc: "Full suite + jailbreak strategies · slowest" },
];

export default function NewScan() {
  const nav = useNavigate();
  const { data: targets } = useQuery({ queryKey: ["targets"], queryFn: api.listTargets });
  const { data: owasp } = useQuery({ queryKey: ["owasp"], queryFn: api.owaspCatalog });

  const [targetId, setTargetId] = useState<number | null>(null);
  const [engines, setEngines] = useState<Engine[]>(["garak", "promptfoo"]);
  const [profile, setProfile] = useState<ScanProfile>("standard");
  const [filter, setFilter] = useState<string[]>([]);
  const [label, setLabel] = useState("");

  // Auto-select the first target so the launch button isn't dead on arrival.
  useEffect(() => {
    if (targetId === null && targets && targets.length > 0) setTargetId(targets[0].id);
  }, [targets, targetId]);

  const start = useMutation({
    mutationFn: (r: ScanRequest) => api.startRun(r),
    onSuccess: (run) => nav(`/runs/${run.id}`),
  });

  function toggle<T>(list: T[], v: T): T[] {
    return list.includes(v) ? list.filter((x) => x !== v) : [...list, v];
  }

  if (targets && targets.length === 0) {
    return <Card><EmptyState icon={<Globe size={38} />} title="Add a target first"
      sub="You need at least one HTTP endpoint or provider before launching a scan."
      action={<Link to="/targets"><Button>Go to targets</Button></Link>} /></Card>;
  }

  const ready = targetId !== null && engines.length > 0;

  return (
    <div className="flex flex-col gap-6 max-w-3xl">
      <SectionTitle title="New scan" sub="Configure a garak + promptfoo assessment" />

      <Card>
        <h3 className="text-sm font-medium mb-3">1 · Target</h3>
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          {targets?.map((t) => (
            <button key={t.id} onClick={() => setTargetId(t.id)}
              className={`flex items-center gap-3 rounded-lg border px-3 py-2.5 text-left transition ${
                targetId === t.id ? "border-[var(--color-brand)] bg-[var(--color-surface-2)]"
                  : "border-[var(--color-border)] hover:border-[var(--color-brand-dim)]"}`}>
              <span className="text-[var(--color-brand)]">{t.type === "http" ? <Globe size={16} /> : <Cpu size={16} />}</span>
              <span className="min-w-0">
                <span className="block text-sm">{t.name}</span>
                <span className="block mono text-[11px] text-[var(--color-muted)] truncate">
                  {t.type === "http" ? t.http?.url : `${t.provider?.provider}:${t.provider?.model}`}</span>
              </span>
            </button>
          ))}
        </div>
      </Card>

      <Card>
        <h3 className="text-sm font-medium mb-3">2 · Engines</h3>
        <div className="grid grid-cols-2 gap-3">
          {(["garak", "promptfoo"] as Engine[]).map((e) => (
            <button key={e} onClick={() => setEngines((g) => toggle(g, e))}
              className={`rounded-lg border px-4 py-3 text-left transition ${
                engines.includes(e) ? "border-[var(--color-brand)] bg-[var(--color-surface-2)]"
                  : "border-[var(--color-border)]"}`}>
              <div className="text-sm font-medium capitalize">{e}</div>
              <div className="text-xs text-[var(--color-muted)] mt-0.5">
                {e === "garak" ? "Probe-based vulnerability scan" : "Adversarial red-team (LLM-judged)"}</div>
            </button>
          ))}
        </div>
      </Card>

      <Card>
        <h3 className="text-sm font-medium mb-3">3 · Profile</h3>
        <div className="grid grid-cols-3 gap-3">
          {PROFILES.map(({ id, icon: Icon, title, desc }) => (
            <button key={id} onClick={() => setProfile(id)}
              className={`rounded-lg border px-4 py-3 text-left transition ${
                profile === id ? "border-[var(--color-brand)] bg-[var(--color-surface-2)]"
                  : "border-[var(--color-border)]"}`}>
              <Icon size={18} className="text-[var(--color-brand)] mb-1.5" />
              <div className="text-sm font-medium">{title}</div>
              <div className="text-[11px] text-[var(--color-muted)] mt-0.5 leading-snug">{desc}</div>
            </button>
          ))}
        </div>
      </Card>

      <Card>
        <h3 className="text-sm font-medium mb-1">4 · OWASP categories <span className="text-[var(--color-muted)] font-normal">(optional — all if none selected)</span></h3>
        <div className="flex flex-wrap gap-2 mt-3">
          {owasp?.map((c) => (
            <button key={c.owasp_id} onClick={() => setFilter((f) => toggle(f, c.owasp_id))}
              title={c.title}
              className={`flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-xs transition ${
                filter.includes(c.owasp_id) ? "border-[var(--color-brand)] bg-[var(--color-surface-2)] text-[var(--color-text)]"
                  : "border-[var(--color-border)] text-[var(--color-muted)]"}`}>
              <OwaspChip id={c.owasp_id} /> {c.short}
            </button>
          ))}
        </div>
      </Card>

      <div className="flex items-center gap-3 pt-1 pb-2">
        <input placeholder="Run label (optional)" value={label} onChange={(e) => setLabel(e.target.value)}
          className="flex-1 rounded-lg bg-[var(--color-bg)] border border-[var(--color-border)] px-3 py-2 text-sm outline-none focus:border-[var(--color-brand-dim)]" />
        <Button disabled={!ready || start.isPending}
          onClick={() => start.mutate({ target_id: targetId!, engines, profile, owasp_filter: filter, label })}>
          {start.isPending ? "Launching…" : "Launch scan"}
        </Button>
      </div>
      {!ready && (
        <p className="text-xs text-[var(--color-muted)] -mt-2">
          {targetId === null ? "Select a target to launch." : "Select at least one engine to launch."}
        </p>
      )}
      {start.isError && <div className="text-sm text-[var(--color-crit)]">{(start.error as Error).message}</div>}
    </div>
  );
}
