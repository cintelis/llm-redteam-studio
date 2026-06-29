import clsx from "clsx";
import type { ReactNode } from "react";
import type { RunStatus, Severity } from "../lib/types";
import { SEVERITY_COLORS } from "../lib/types";

export function Card({ className, children }: { className?: string; children: ReactNode }) {
  return <div className={clsx("card p-5", className)}>{children}</div>;
}

export function SectionTitle({ title, sub, right }: { title: string; sub?: string; right?: ReactNode }) {
  return (
    <div className="flex items-end justify-between mb-4">
      <div>
        <h2 className="text-lg font-semibold tracking-tight">{title}</h2>
        {sub && <p className="text-sm text-[var(--color-muted)] mt-0.5">{sub}</p>}
      </div>
      {right}
    </div>
  );
}

export function StatCard({ label, value, hint, tone = "default" }: {
  label: string; value: ReactNode; hint?: string;
  tone?: "default" | "good" | "bad" | "warn";
}) {
  const toneColor = {
    default: "var(--color-text)", good: "var(--color-safe)",
    bad: "var(--color-crit)", warn: "var(--color-high)",
  }[tone];
  return (
    <Card className="flex flex-col gap-1">
      <span className="text-xs uppercase tracking-wider text-[var(--color-muted)]">{label}</span>
      <span className="text-3xl font-semibold tabular-nums" style={{ color: toneColor }}>{value}</span>
      {hint && <span className="text-xs text-[var(--color-muted)]">{hint}</span>}
    </Card>
  );
}

export function SeverityBadge({ severity, count }: { severity: Severity; count?: number }) {
  const color = SEVERITY_COLORS[severity];
  return (
    <span className="inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-medium"
          style={{ color, background: `color-mix(in srgb, ${color} 14%, transparent)`,
                   border: `1px solid color-mix(in srgb, ${color} 35%, transparent)` }}>
      <span className="size-1.5 rounded-full" style={{ background: color }} />
      {severity}{count !== undefined && <span className="tabular-nums opacity-80">· {count}</span>}
    </span>
  );
}

export function OwaspChip({ id }: { id: string }) {
  return (
    <span className="mono inline-block rounded-md bg-[var(--color-surface-2)] border border-[var(--color-border)]
                     px-1.5 py-0.5 text-[11px] text-[var(--color-brand)]">{id}</span>
  );
}

const STATUS_STYLE: Record<RunStatus, { c: string; label: string }> = {
  queued: { c: "var(--color-info)", label: "Queued" },
  running: { c: "var(--color-brand)", label: "Running" },
  completed: { c: "var(--color-safe)", label: "Completed" },
  failed: { c: "var(--color-crit)", label: "Failed" },
  cancelled: { c: "var(--color-muted)", label: "Cancelled" },
};

export function StatusPill({ status }: { status: RunStatus }) {
  const s = STATUS_STYLE[status];
  return (
    <span className="inline-flex items-center gap-1.5 text-xs font-medium" style={{ color: s.c }}>
      <span className={clsx("size-2 rounded-full", status === "running" && "animate-pulse")}
            style={{ background: s.c }} />
      {s.label}
    </span>
  );
}

export function Button({ children, onClick, variant = "primary", disabled, type = "button" }: {
  children: ReactNode; onClick?: () => void;
  variant?: "primary" | "ghost" | "danger"; disabled?: boolean;
  type?: "button" | "submit";
}) {
  const styles = {
    primary: "bg-[var(--color-brand)] text-[#04221d] hover:brightness-110 font-semibold",
    ghost: "bg-[var(--color-surface-2)] text-[var(--color-text)] border border-[var(--color-border)] hover:border-[var(--color-brand-dim)]",
    danger: "bg-transparent text-[var(--color-crit)] border border-[color-mix(in_srgb,var(--color-crit)_40%,transparent)] hover:bg-[color-mix(in_srgb,var(--color-crit)_12%,transparent)]",
  }[variant];
  return (
    <button type={type} onClick={onClick} disabled={disabled}
            className={clsx("rounded-lg px-4 py-2 text-sm transition disabled:opacity-40 disabled:cursor-not-allowed", styles)}>
      {children}
    </button>
  );
}

export function EmptyState({ icon, title, sub, action }: {
  icon: ReactNode; title: string; sub: string; action?: ReactNode;
}) {
  return (
    <div className="flex flex-col items-center justify-center text-center py-16 px-6">
      <div className="text-[var(--color-brand)] opacity-70 mb-4">{icon}</div>
      <h3 className="text-base font-medium">{title}</h3>
      <p className="text-sm text-[var(--color-muted)] mt-1 max-w-sm">{sub}</p>
      {action && <div className="mt-5">{action}</div>}
    </div>
  );
}

export function ResilienceBar({ value }: { value: number | null }) {
  if (value === null) return <span className="text-xs text-[var(--color-muted)]">—</span>;
  const color = value >= 90 ? "var(--color-safe)" : value >= 70 ? "var(--color-med)" : "var(--color-crit)";
  return (
    <div className="flex items-center gap-2 min-w-[120px]">
      <div className="h-1.5 flex-1 rounded-full bg-[var(--color-surface-2)] overflow-hidden">
        <div className="h-full rounded-full transition-all" style={{ width: `${value}%`, background: color }} />
      </div>
      <span className="text-xs tabular-nums" style={{ color }}>{value}%</span>
    </div>
  );
}
