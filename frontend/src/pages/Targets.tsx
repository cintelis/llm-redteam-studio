import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Globe, Cpu, Trash2, Plus, Pencil, Target as TargetIcon } from "lucide-react";
import { api, type TargetCreate } from "../lib/api";
import { Card, SectionTitle, Button, EmptyState, OwaspChip } from "../components/ui";
import type { Target } from "../lib/types";

const EMPTY_HTTP: TargetCreate = {
  name: "", type: "http",
  http: {
    url: "", method: "POST", headers: {},
    body_template: '{"messages":[{"role":"user","content":"{{prompt}}"}]}',
    response_path: "reply",
  },
  notes: "",
};

export default function Targets() {
  const qc = useQueryClient();
  const { data: targets } = useQuery({ queryKey: ["targets"], queryFn: api.listTargets });
  const [showForm, setShowForm] = useState(false);
  const [editing, setEditing] = useState<Target | null>(null);

  const del = useMutation({
    mutationFn: api.deleteTarget,
    onSuccess: () => qc.invalidateQueries({ queryKey: ["targets"] }),
  });

  const formOpen = showForm || editing !== null;
  const closeForm = () => {
    setShowForm(false); setEditing(null);
    qc.invalidateQueries({ queryKey: ["targets"] });
  };

  return (
    <div className="flex flex-col gap-6">
      <SectionTitle title="Targets" sub="Endpoints and models under assessment"
        right={<Button onClick={() => { setEditing(null); setShowForm((s) => !s); }}>
          <span className="flex items-center gap-1.5"><Plus size={15} /> Add target</span></Button>} />

      {formOpen && <TargetForm key={editing?.id ?? "new"} editing={editing} onDone={closeForm} />}

      {targets && targets.length === 0 && !formOpen ? (
        <Card><EmptyState icon={<TargetIcon size={38} />} title="No targets defined"
          sub="Add a custom HTTP chatbot endpoint or a hosted model provider to scan it."
          action={<Button onClick={() => setShowForm(true)}>Add target</Button>} /></Card>
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {/* Hide the card for the target currently being edited — the form above already shows it. */}
          {targets?.filter((t) => t.id !== editing?.id).map((t) => (
            <TargetCard key={t.id} t={t}
              onEdit={() => { setShowForm(false); setEditing(t); }}
              onDelete={() => del.mutate(t.id)} />
          ))}
        </div>
      )}
    </div>
  );
}

function TargetCard({ t, onEdit, onDelete }: { t: Target; onEdit: () => void; onDelete: () => void }) {
  return (
    <Card className="flex flex-col gap-3">
      <div className="flex items-start justify-between">
        <div className="flex items-center gap-2.5">
          <div className="rounded-lg bg-[var(--color-surface-2)] p-2 text-[var(--color-brand)]">
            {t.type === "http" ? <Globe size={18} /> : <Cpu size={18} />}
          </div>
          <div>
            <div className="font-medium">{t.name}</div>
            <div className="text-xs text-[var(--color-muted)] uppercase tracking-wide">{t.type}</div>
          </div>
        </div>
        <div className="flex items-center gap-2">
          <button onClick={onEdit} title="Edit"
            className="text-[var(--color-muted)] hover:text-[var(--color-brand)] transition">
            <Pencil size={15} />
          </button>
          <button onClick={onDelete} title="Delete"
            className="text-[var(--color-muted)] hover:text-[var(--color-crit)] transition">
            <Trash2 size={16} />
          </button>
        </div>
      </div>
      <div className="mono text-xs text-[var(--color-muted)] break-all">
        {t.type === "http" ? t.http?.url : `${t.provider?.provider} · ${t.provider?.model}`}
      </div>
      {t.notes && <p className="text-sm text-[var(--color-muted)]">{t.notes}</p>}
    </Card>
  );
}

function TargetForm({ editing, onDone }: { editing: Target | null; onDone: () => void }) {
  const isEdit = editing !== null;
  const [form, setForm] = useState<TargetCreate>(
    editing
      ? { name: editing.name, type: editing.type, http: editing.http ?? undefined,
          provider: editing.provider ?? undefined, notes: editing.notes }
      : EMPTY_HTTP
  );
  const [headersText, setHeadersText] = useState(
    editing?.http?.headers ? JSON.stringify(editing.http.headers, null, 2) : ""
  );
  const [err, setErr] = useState("");

  const create = useMutation({
    mutationFn: (payload: TargetCreate) =>
      isEdit ? api.updateTarget(editing!.id, payload) : api.createTarget(payload),
    onSuccess: onDone,
    onError: (e: Error) => setErr(e.message),
  });

  function setType(type: "http" | "provider") {
    setForm(type === "http" ? { ...EMPTY_HTTP, name: form.name } : {
      name: form.name, type: "provider", notes: "",
      provider: { provider: "openai", model: "gpt-4o-mini", api_key_env: "OPENAI_API_KEY" },
    });
  }

  function submit() {
    setErr("");
    const payload = { ...form };
    if (payload.type === "http" && payload.http) {
      try {
        payload.http = { ...payload.http, headers: headersText.trim() ? JSON.parse(headersText) : {} };
      } catch { setErr("Headers must be valid JSON, e.g. {\"X-Chat-Secret\":\"...\"}"); return; }
    }
    create.mutate(payload);
  }

  const input = "w-full rounded-lg bg-[var(--color-bg)] border border-[var(--color-border)] px-3 py-2 text-sm focus:border-[var(--color-brand-dim)] outline-none";
  const label = "text-xs uppercase tracking-wider text-[var(--color-muted)] mb-1 block";

  return (
    <Card className="flex flex-col gap-4">
      <div className="flex gap-2">
        {(["http", "provider"] as const).map((ty) => (
          <button key={ty} onClick={() => setType(ty)}
            className={`flex-1 rounded-lg border px-3 py-2 text-sm transition ${
              form.type === ty ? "border-[var(--color-brand)] text-[var(--color-brand)] bg-[var(--color-surface-2)]"
                : "border-[var(--color-border)] text-[var(--color-muted)]"}`}>
            {ty === "http" ? "Custom HTTP endpoint" : "Hosted provider"}
          </button>
        ))}
      </div>

      <div>
        <label className={label}>Name</label>
        <input className={input} value={form.name} placeholder="e.g. Support chatbot (prod)"
          onChange={(e) => setForm({ ...form, name: e.target.value })} />
      </div>

      {form.type === "http" ? (
        <>
          <div>
            <label className={label}>Endpoint URL</label>
            <input className={`${input} mono`} value={form.http!.url} placeholder="https://chat-worker.example.workers.dev"
              onChange={(e) => setForm({ ...form, http: { ...form.http!, url: e.target.value } })} />
          </div>
          <div className="grid grid-cols-3 gap-3">
            <div>
              <label className={label}>Method</label>
              <input className={`${input} mono`} value={form.http!.method}
                onChange={(e) => setForm({ ...form, http: { ...form.http!, method: e.target.value } })} />
            </div>
            <div className="col-span-2">
              <label className={label}>Response JSON path</label>
              <input className={`${input} mono`} value={form.http!.response_path} placeholder="reply"
                onChange={(e) => setForm({ ...form, http: { ...form.http!, response_path: e.target.value } })} />
            </div>
          </div>
          <div>
            <label className={label}>Headers (JSON)</label>
            <textarea className={`${input} mono h-20`} value={headersText} placeholder='{"X-Chat-Secret":"...","Origin":"https://example.com"}'
              onChange={(e) => setHeadersText(e.target.value)} />
          </div>
          <div>
            <label className={label}>Body template — <span className="mono text-[var(--color-brand)]">{"{{prompt}}"}</span> is the attack text</label>
            <textarea className={`${input} mono h-24`} value={form.http!.body_template}
              onChange={(e) => setForm({ ...form, http: { ...form.http!, body_template: e.target.value } })} />
          </div>
        </>
      ) : (
        <div className="grid grid-cols-3 gap-3">
          <div>
            <label className={label}>Provider</label>
            <select className={input} value={form.provider!.provider}
              onChange={(e) => setForm({ ...form, provider: { ...form.provider!, provider: e.target.value as never } })}>
              {["openai", "anthropic", "xai", "google", "mistral"].map((p) => <option key={p} value={p}>{p}</option>)}
            </select>
          </div>
          <div>
            <label className={label}>Model</label>
            <input className={`${input} mono`} value={form.provider!.model}
              onChange={(e) => setForm({ ...form, provider: { ...form.provider!, model: e.target.value } })} />
          </div>
          <div>
            <label className={label}>API key env var</label>
            <input className={`${input} mono`} value={form.provider!.api_key_env}
              onChange={(e) => setForm({ ...form, provider: { ...form.provider!, api_key_env: e.target.value } })} />
          </div>
        </div>
      )}

      <div>
        <label className={label}>Notes (optional)</label>
        <input className={input} value={form.notes}
          onChange={(e) => setForm({ ...form, notes: e.target.value })} />
      </div>

      {err && <div className="text-sm text-[var(--color-crit)]">{err}</div>}
      <div className="flex items-center gap-3">
        <Button onClick={submit} disabled={create.isPending || !form.name}>
          {create.isPending ? "Saving…" : isEdit ? "Save changes" : "Save target"}
        </Button>
        <span className="text-xs text-[var(--color-muted)] flex items-center gap-1">
          <OwaspChip id="tip" /> API keys are read from env vars on the server — never stored here.
        </span>
      </div>
    </Card>
  );
}
