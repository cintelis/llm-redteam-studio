import { NavLink, useLocation } from "react-router-dom";
import type { ReactNode } from "react";
import clsx from "clsx";
import { LayoutDashboard, Crosshair, Target as TargetIcon, History, ShieldHalf, Plus, GitCompare, ListChecks } from "lucide-react";

const NAV = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard, end: true },
  { to: "/scan", label: "New Scan", icon: Crosshair, end: false },
  { to: "/targets", label: "Targets", icon: TargetIcon, end: false },
  { to: "/runs", label: "Runs", icon: History, end: false },
  { to: "/findings", label: "Findings", icon: ListChecks, end: false },
  { to: "/compare", label: "Compare", icon: GitCompare, end: false },
];

export default function Layout({ children }: { children: ReactNode }) {
  const loc = useLocation();
  return (
    <div className="relative z-10 flex min-h-screen">
      <aside className="w-60 shrink-0 self-start sticky top-0 h-screen overflow-y-auto border-r border-[var(--color-border)] bg-[var(--color-surface)]/60 backdrop-blur px-4 py-5 flex flex-col">
        <div className="flex items-center gap-2.5 px-2 mb-8">
          <ShieldHalf className="text-[var(--color-brand)]" size={26} />
          <div className="leading-tight">
            <div className="font-semibold tracking-tight">Red Team Studio</div>
            <div className="text-[10px] uppercase tracking-widest text-[var(--color-muted)]">OWASP LLM Top 10</div>
          </div>
        </div>

        <nav className="flex flex-col gap-1">
          {NAV.map(({ to, label, icon: Icon, end }) => (
            <NavLink key={to} to={to} end={end}
              className={({ isActive }) => clsx(
                "flex items-center gap-3 rounded-lg px-3 py-2 text-sm transition",
                isActive
                  ? "bg-[var(--color-surface-2)] text-[var(--color-text)] border border-[var(--color-border)]"
                  : "text-[var(--color-muted)] hover:text-[var(--color-text)]"
              )}>
              <Icon size={17} /> {label}
            </NavLink>
          ))}
        </nav>

        <NavLink to="/scan"
          className="mt-6 flex items-center justify-center gap-2 rounded-lg bg-[var(--color-brand)] px-3 py-2 text-sm font-semibold text-[#04221d] hover:brightness-110 transition">
          <Plus size={16} /> Launch scan
        </NavLink>

        <div className="mt-auto px-2 pt-6 text-[11px] text-[var(--color-muted)] leading-relaxed">
          Engines: <span className="text-[var(--color-text)]">garak</span> ·{" "}
          <span className="text-[var(--color-text)]">promptfoo</span>
          <div className="mt-1 opacity-70">Authorized testing only.</div>
        </div>
      </aside>

      <main key={loc.pathname} className="flex-1 min-w-0 px-8 py-7 max-w-[1400px]">
        {children}
      </main>
    </div>
  );
}
