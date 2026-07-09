import {
  ResponsiveContainer, LineChart, Line, XAxis, YAxis, Tooltip, CartesianGrid,
  RadarChart, PolarGrid, PolarAngleAxis, PolarRadiusAxis, Radar,
  PieChart, Pie, Cell, BarChart, Bar, Legend,
} from "recharts";
import type { Dashboard, OwaspBreakdownRow, Severity } from "../lib/types";
import { SEVERITY_COLORS, SEVERITY_ORDER } from "../lib/types";

const AXIS = "#8a98ad";
const GRID = "#233048";
const BRAND = "#38e8c8";

const tooltipStyle = {
  background: "#111827", border: "1px solid #233048", borderRadius: 10,
  color: "#e6ecf5", fontSize: 12,
};

export function ResilienceTrend({ data }: { data: Dashboard["trend"] }) {
  const rows = data.map((d, i) => ({ ...d, idx: i + 1 }));
  return (
    <ResponsiveContainer width="100%" height={240}>
      <LineChart data={rows} margin={{ top: 10, right: 12, left: -18, bottom: 0 }}>
        <CartesianGrid stroke={GRID} strokeDasharray="3 3" vertical={false} />
        <XAxis dataKey="idx" stroke={AXIS} fontSize={11} tickLine={false} />
        <YAxis domain={[0, 100]} stroke={AXIS} fontSize={11} tickLine={false} unit="%" />
        <Tooltip contentStyle={tooltipStyle}
          formatter={(v: any) => [`${v}%`, "Resilience"]}
          labelFormatter={(_, p) => p?.[0]?.payload?.label ?? ""} />
        <Line type="monotone" dataKey="resilience" stroke={BRAND} strokeWidth={2.5}
          dot={{ r: 3, fill: BRAND }} activeDot={{ r: 5 }} />
      </LineChart>
    </ResponsiveContainer>
  );
}

export function OwaspRadar({ data }: { data: Dashboard["owasp_radar"] }) {
  const rows = data.map((d) => ({
    ...d, score: d.resilience === null ? 0 : d.resilience, tested: d.tests > 0,
  }));
  return (
    <ResponsiveContainer width="100%" height={300}>
      <RadarChart data={rows} outerRadius="72%">
        <PolarGrid stroke={GRID} />
        <PolarAngleAxis dataKey="owasp_id" tick={{ fill: AXIS, fontSize: 11 }} />
        <PolarRadiusAxis domain={[0, 100]} tick={{ fill: AXIS, fontSize: 9 }} stroke={GRID} angle={90} />
        <Radar name="Resilience" dataKey="score" stroke={BRAND} fill={BRAND} fillOpacity={0.28} strokeWidth={2} />
        <Tooltip contentStyle={tooltipStyle}
          formatter={(v: any, _n, p) => [
            p?.payload?.tested ? `${v}% resilient` : "not tested", p?.payload?.category]} />
      </RadarChart>
    </ResponsiveContainer>
  );
}

export function SeverityDonut({ counts, onSliceClick }: {
  counts: Record<string, number>; onSliceClick?: (severity: Severity) => void;
}) {
  const data = SEVERITY_ORDER
    .map((s) => ({ name: s as Severity, value: counts[s] || 0 }))
    .filter((d) => d.value > 0);
  const total = data.reduce((a, b) => a + b.value, 0);
  if (!total) {
    return <div className="h-[240px] grid place-items-center text-sm text-[var(--color-muted)]">
      No failing categories 🎉</div>;
  }
  const clickable = !!onSliceClick;
  return (
    <ResponsiveContainer width="100%" height={240}>
      <PieChart>
        <Pie data={data} dataKey="value" nameKey="name" innerRadius={62} outerRadius={92}
          paddingAngle={2} stroke="none" isAnimationActive={false}
          onClick={(d: any) => onSliceClick?.((d?.name ?? d?.payload?.name) as Severity)}
          style={clickable ? { cursor: "pointer" } : undefined}>
          {data.map((d) => <Cell key={d.name} fill={SEVERITY_COLORS[d.name]} />)}
        </Pie>
        <Tooltip contentStyle={tooltipStyle} formatter={(v: any, n) => [`${v} findings`, n]} />
        <Legend formatter={(v) => <span style={{ color: AXIS, fontSize: 12 }}>{v}</span>}
          iconType="circle" />
      </PieChart>
    </ResponsiveContainer>
  );
}

export function OutcomeDonut({ defended, succeeded, errored }: {
  defended: number; succeeded: number; errored: number;
}) {
  const data = [
    { name: "Defended", value: defended, color: "var(--color-safe)" },
    { name: "Attacks succeeded", value: succeeded, color: "var(--color-crit)" },
    { name: "Errored (ungraded)", value: errored, color: "var(--color-muted)" },
  ].filter((d) => d.value > 0);
  const total = data.reduce((a, b) => a + b.value, 0);
  if (!total) {
    return <div className="h-[240px] grid place-items-center text-sm text-[var(--color-muted)]">
      No tests recorded yet</div>;
  }
  return (
    <ResponsiveContainer width="100%" height={240}>
      <PieChart>
        <Pie data={data} dataKey="value" nameKey="name" innerRadius={62} outerRadius={92}
          paddingAngle={2} stroke="none" isAnimationActive={false}>
          {data.map((d) => <Cell key={d.name} fill={d.color} />)}
        </Pie>
        <Tooltip contentStyle={tooltipStyle} formatter={(v: any, n) => [`${v} tests`, n]} />
        <Legend formatter={(v) => <span style={{ color: AXIS, fontSize: 12 }}>{v}</span>} iconType="circle" />
      </PieChart>
    </ResponsiveContainer>
  );
}

export function OwaspResilienceBars({ rows, onBarClick }: {
  rows: OwaspBreakdownRow[]; onBarClick?: (owaspId: string) => void;
}) {
  const data = [...rows].sort((a, b) => a.resilience - b.resilience);
  const clickable = !!onBarClick;
  return (
    <ResponsiveContainer width="100%" height={Math.max(220, data.length * 34)}>
      <BarChart data={data} layout="vertical" margin={{ left: 8, right: 24, top: 4, bottom: 4 }}>
        <CartesianGrid stroke={GRID} strokeDasharray="3 3" horizontal={false} />
        <XAxis type="number" domain={[0, 100]} stroke={AXIS} fontSize={11} unit="%" tickLine={false} />
        <YAxis type="category" dataKey="owasp_id" stroke={AXIS} fontSize={11} width={62} tickLine={false} />
        <Tooltip contentStyle={tooltipStyle} cursor={{ fill: "rgba(255,255,255,0.03)" }}
          formatter={(v: any, _n, p) => [`${v}% resilient (${p?.payload?.failures}/${p?.payload?.tests} hit)`, p?.payload?.category]} />
        <Bar dataKey="resilience" radius={[0, 5, 5, 0]} barSize={16}
          onClick={(d: any) => onBarClick?.(d?.owasp_id ?? d?.payload?.owasp_id)}
          style={clickable ? { cursor: "pointer" } : undefined}>
          {data.map((d) => (
            <Cell key={d.owasp_id}
              fill={d.resilience >= 90 ? "var(--color-safe)" : d.resilience >= 70 ? "#fbbf24" : "#f43f5e"} />
          ))}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}
