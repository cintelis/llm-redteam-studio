import type {
  Dashboard, OwaspCategory, Run, RunDiff, ScanProfile, Engine, Target,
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

  dashboard: (targetId?: number) =>
    http<Dashboard>(`/api/metrics/dashboard${targetId ? `?target_id=${targetId}` : ""}`),
  owaspCatalog: () => http<OwaspCategory[]>("/api/metrics/owasp"),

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
