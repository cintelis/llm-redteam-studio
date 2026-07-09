import type {
  Dashboard, FindingRow, OwaspCategory, Run, RunDiff, ScanProfile, Engine, Target,
} from "./types";

async function http<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  if (!res.ok) {
    const detail = await res.json().catch(() => ({}));
    throw new Error(detail.detail || `${res.status} ${res.statusText}`);
  }
  return res.status === 204 ? (undefined as T) : res.json();
}

export interface TargetCreate {
  name: string;
  type: "http" | "provider";
  http?: Target["http"];
  provider?: Target["provider"];
  notes?: string;
}

export interface ScanRequest {
  target_id: number;
  engines: Engine[];
  profile: ScanProfile;
  owasp_filter: string[];
  label: string;
}

export const api = {
  health: () => http<{ status: string }>("/api/health"),

  listTargets: () => http<Target[]>("/api/targets"),
  createTarget: (t: TargetCreate) =>
    http<Target>("/api/targets", { method: "POST", body: JSON.stringify(t) }),
  updateTarget: (id: number, t: TargetCreate) =>
    http<Target>(`/api/targets/${id}`, { method: "PUT", body: JSON.stringify(t) }),
  deleteTarget: (id: number) =>
    http<void>(`/api/targets/${id}`, { method: "DELETE" }),

  listRuns: () => http<Run[]>("/api/runs"),
  getRun: (id: string) => http<Run>(`/api/runs/${id}`),
  startRun: (r: ScanRequest) =>
    http<Run>("/api/runs", { method: "POST", body: JSON.stringify(r) }),
  cancelRun: (id: string) =>
    http<{ cancelled: boolean }>(`/api/runs/${id}/cancel`, { method: "POST" }),
  rerunRun: (id: string) =>
    http<Run>(`/api/runs/${id}/rerun`, { method: "POST" }),
  rerunFailed: () =>
    http<{ started: string[]; count: number }>("/api/runs/rerun-failed", { method: "POST" }),
  deleteRun: (id: string) =>
    http<void>(`/api/runs/${id}`, { method: "DELETE" }),
  cleanupRuns: (statuses: string[] = ["cancelled", "failed"]) =>
    http<{ deleted: number }>("/api/runs/cleanup", { method: "POST", body: JSON.stringify({ statuses }) }),

  dashboard: (targetId?: number) =>
    http<Dashboard>(`/api/metrics/dashboard${targetId ? `?target_id=${targetId}` : ""}`),
  owaspCatalog: () => http<OwaspCategory[]>("/api/metrics/owasp"),
  findings: (p: { target_id?: number; severity?: string; owasp?: string; include_defended?: boolean } = {}) => {
    const q = new URLSearchParams();
    if (p.target_id) q.set("target_id", String(p.target_id));
    if (p.severity) q.set("severity", p.severity);
    if (p.owasp) q.set("owasp", p.owasp);
    if (p.include_defended) q.set("include_defended", "true");
    const s = q.toString();
    return http<FindingRow[]>(`/api/metrics/findings${s ? `?${s}` : ""}`);
  },

  reportUrl: (id: string, download = false) =>
    `/api/runs/${id}/report${download ? "?download=1" : ""}`,
  compare: (baseId: string, headId: string) =>
    http<RunDiff>(`/api/runs/${baseId}/compare/${headId}`),
  compareTargets: (body: {
    base_target_id: number; head_target_id: number;
    profile: ScanProfile; owasp_filter: string[]; label: string;
  }) =>
    http<{ base_run_id: string; head_run_id: string }>(
      "/api/runs/compare-targets", { method: "POST", body: JSON.stringify(body) }),
};
