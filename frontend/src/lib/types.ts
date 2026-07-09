export type TargetType = "http" | "provider";
export type Engine = "garak" | "promptfoo";
export type ScanProfile = "quick" | "standard" | "deep";
export type Severity = "critical" | "high" | "medium" | "low" | "info";
export type RunStatus = "queued" | "running" | "completed" | "failed" | "cancelled";

export interface HttpTargetSpec {
  url: string;
  method: string;
  headers: Record<string, string>;
  body_template: string;
  response_path: string;
}

export interface ProviderTargetSpec {
  provider: "openai" | "anthropic" | "xai" | "google" | "mistral";
  model: string;
  api_key_env: string;
}

export interface Target {
  id: number;
  name: string;
  type: TargetType;
  http?: HttpTargetSpec | null;
  provider?: ProviderTargetSpec | null;
  notes: string;
  created_at: string;
}

export interface Attempt {
  outcome: "failed" | "passed" | "error";
  prompt: string;
  response: string;
  reason: string;
  strategy: string;
}

export interface Finding {
  engine: Engine;
  owasp_id: string;
  category: string;
  probe: string;
  severity: Severity;
  title: string;
  detail: string;
  passed: number;
  failed: number;
  errors: number;
  total: number;
  example: string;
  attempts: Attempt[];
}

export interface OwaspBreakdownRow {
  owasp_id: string;
  category: string;
  tests: number;
  failures: number;
  resilience: number;
  worst_severity: Severity;
}

export interface RunMetrics {
  total_tests: number;
  total_failures: number;
  attempts: number;
  resilience: number;
  severity_counts: Record<string, number>;
  owasp_breakdown: OwaspBreakdownRow[];
}

export interface Run {
  id: string;
  target_id: number;
  target_name: string;
  label: string;
  engines: Engine[];
  profile: ScanProfile;
  owasp_filter: string[];
  status: RunStatus;
  created_at: string;
  started_at: string;
  finished_at: string;
  metrics: RunMetrics;
  findings: Finding[];
  log: string[];
  error: string;
}

export interface OwaspCategory {
  owasp_id: string;
  title: string;
  short: string;
}

export interface FindingRow {
  run_id: string;
  run_label: string;
  run_at: string;
  target_id: number;
  target_name: string;
  engine: Engine;
  owasp_id: string;
  category: string;
  probe: string;
  severity: Severity;
  passed: number;
  failed: number;
  errors: number;
  total: number;
  example: string;
  attempts: Attempt[];
}

export interface Dashboard {
  summary: {
    runs: number;
    targets: number;
    total_tests: number;
    total_failures: number;
    total_errors: number;
    resilience: number | null;
  };
  severity_totals: Record<string, number>;
  owasp_radar: {
    owasp_id: string;
    short: string;
    category: string;
    tests: number;
    failures: number;
    resilience: number | null;
  }[];
  trend: {
    run_id: string;
    label: string;
    at: string;
    resilience: number;
    tests: number;
  }[];
}

export type DiffStatus = "regressed" | "new" | "improved" | "removed" | "unchanged";

export interface DiffRow {
  engine: Engine;
  probe: string;
  owasp_id: string;
  category: string;
  status: DiffStatus;
  base_resilience: number | null;
  head_resilience: number | null;
  base_failed: number | null;
  head_failed: number | null;
  severity: Severity;
}

export interface RunDiff {
  base: { id: string; label: string; resilience: number; at: string };
  head: { id: string; label: string; resilience: number; at: string };
  resilience_delta: number;
  status_counts: Partial<Record<DiffStatus, number>>;
  owasp: {
    owasp_id: string;
    category: string;
    base_resilience: number | null;
    head_resilience: number | null;
    delta: number | null;
  }[];
  rows: DiffRow[];
}

export const DIFF_STATUS_COLORS: Record<DiffStatus, string> = {
  regressed: "var(--color-crit)",
  new: "var(--color-low)",
  improved: "var(--color-safe)",
  removed: "var(--color-muted)",
  unchanged: "var(--color-muted)",
};

export const SEVERITY_COLORS: Record<Severity, string> = {
  critical: "var(--color-crit)",
  high: "var(--color-high)",
  medium: "var(--color-med)",
  low: "var(--color-low)",
  info: "var(--color-info)",
};

export const SEVERITY_ORDER: Severity[] = ["critical", "high", "medium", "low", "info"];
