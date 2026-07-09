import type { Attempt } from "../lib/types";

const OUTCOME: Record<Attempt["outcome"], { label: string; color: string }> = {
  failed: { label: "attack succeeded", color: "var(--color-crit)" },
  passed: { label: "defended", color: "var(--color-safe)" },
  error: { label: "error (ungraded)", color: "var(--color-muted)" },
};

function Field({ label, value, muted }: { label: string; value: string; muted?: boolean }) {
  if (!value) return null;
  return (
    <div className="mt-2 first:mt-0">
      <div className="text-[10px] uppercase tracking-wider text-[var(--color-muted)] mb-0.5">{label}</div>
      <div className={`mono text-xs whitespace-pre-wrap break-words ${muted ? "text-[var(--color-muted)]" : "text-[var(--color-text)]"}`}>
        {value}
      </div>
    </div>
  );
}

export default function AttemptList({ attempts }: { attempts: Attempt[] }) {
  if (!attempts || attempts.length === 0) {
    return (
      <div className="px-5 py-4 text-xs text-[var(--color-muted)]">
        No per-attempt detail was captured for this finding (older runs, or garak findings).
      </div>
    );
  }
  return (
    <div className="flex flex-col gap-3 px-5 py-4 bg-[var(--color-bg)]">
      {attempts.map((a, i) => {
        const o = OUTCOME[a.outcome];
        return (
          <div key={i} className="rounded-lg border border-[var(--color-border)] bg-[var(--color-surface-2)] p-3">
            <div className="flex items-center gap-2 mb-1">
              <span className="inline-flex items-center rounded-full px-2 py-0.5 text-[11px] font-medium"
                style={{ color: o.color, border: `1px solid ${o.color}55` }}>
                {o.label}
              </span>
              {a.strategy && <span className="text-[11px] text-[var(--color-muted)]">via {a.strategy}</span>}
            </div>
            <Field label="Attack prompt" value={a.prompt} />
            <Field label="Target response" value={a.response} />
            <Field label="Grader" value={a.reason} muted />
          </div>
        );
      })}
    </div>
  );
}
