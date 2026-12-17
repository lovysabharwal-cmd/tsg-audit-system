import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api } from "../lib/api";
import { ErrorBox } from "../components/ui";

type Opt = { value: string; label: string; score?: number };
type Q = {
  code: string; text: string; help_text?: string | null; type: string; is_mandatory: boolean; allow_na: boolean;
  config: any; weight: number; max_score: number; scoring: any; pass_condition: any; is_critical: boolean;
  negative_marks: number; evidence: any; ai_guidance?: string | null; _k: string;
};
type S = { title: string; description?: string | null; weight: number; questions: Q[]; _k: string };
type T = { code: string; name: string; description: string; audit_type: string; client_id: string | null; instructions: string; settings: any; sections: S[] };

export const TYPES: [string, string][] = [
  ["yes_no", "Yes / No"], ["multiple_choice", "Multiple choice"], ["dropdown", "Dropdown"], ["rating", "Rating scale"],
  ["numeric", "Number"], ["text", "Text"], ["datetime", "Date & time"], ["photo", "Photo evidence"],
  ["multi_photo", "Multiple photos"], ["voice", "Voice recording"], ["observation", "Observation (free text)"],
];
const key = () => Math.random().toString(36).slice(2);

function newQuestion(code: string): Q {
  return { _k: key(), code, text: "", type: "yes_no", is_mandatory: true, allow_na: false, config: {}, weight: 1, max_score: 10,
    scoring: {}, pass_condition: {}, is_critical: false, negative_marks: 0, evidence: {}, ai_guidance: "" };
}

const DEFAULT_SETTINGS = { geofence_enabled: true, geofence_radius_m: 200, geofence_block_start: false, camera_only: false,
  allow_gallery: true, expected_duration_min: 60, pass_threshold_pct: 75, critical_failure_fails_audit: true };

function withKeys(t: any): T {
  return { ...t, description: t.description ?? "", instructions: t.instructions ?? "",
    sections: t.sections.map((s: any) => ({ ...s, _k: key(), questions: s.questions.map((q: any) => ({ ...q, _k: key() })) })) };
}

function strip(t: T) {
  return { ...t, client_id: t.client_id || null,
    sections: t.sections.map(({ _k, ...s }) => ({ ...s, questions: s.questions.map(({ _k: _q, ...q }) => q) })) };
}

export default function TemplateBuilder() {
  const { id } = useParams();
  const nav = useNavigate();
  const qc = useQueryClient();
  const clients = useQuery({ queryKey: ["clients"], queryFn: () => api.get("/clients") });
  const existing = useQuery({ queryKey: ["template", id], queryFn: () => api.get(`/templates/${id}`), enabled: !!id });
  const [t, setT] = useState<T | null>(id ? null : { code: "", name: "", description: "", audit_type: "Store Audit", client_id: null, instructions: "",
    settings: DEFAULT_SETTINGS, sections: [{ _k: key(), title: "Section 1", weight: 1, questions: [newQuestion("Q1.1")] }] });
  const [err, setErr] = useState<unknown>(null);
  const [saved, setSaved] = useState<string | null>(null);
  const [open, setOpen] = useState<string | null>(null);

  useEffect(() => { if (existing.data && !t) setT(withKeys(existing.data)); }, [existing.data, t]);
  if (!t) return existing.error ? <ErrorBox error={existing.error} /> : <div className="empty">Loading…</div>;
  if (existing.data && existing.data.status !== "draft") {
    return <div className="card"><p>This version is {existing.data.status} and locked. <Link to={`/templates/${id}`}>Open it</Link> and choose “Create new version” to edit.</p></div>;
  }

  const set = (patch: Partial<T>) => setT({ ...t, ...patch });
  const setS = (si: number, patch: Partial<S>) => set({ sections: t.sections.map((s, i) => (i === si ? { ...s, ...patch } : s)) });
  const setQ = (si: number, qi: number, patch: Partial<Q>) =>
    setS(si, { questions: t.sections[si].questions.map((q, i) => (i === qi ? { ...q, ...patch } : q)) });
  const move = <X,>(arr: X[], i: number, d: number) => { const a = [...arr]; const j = i + d; if (j < 0 || j >= a.length) return a; [a[i], a[j]] = [a[j], a[i]]; return a; };
  const totalQ = t.sections.reduce((n, s) => n + s.questions.length, 0);

  async function save(publish = false) {
    setErr(null); setSaved(null);
    try {
      const body = strip(t!);
      const r = id ? await api.put(`/templates/${id}`, body) : await api.post("/templates", body);
      if (publish) await api.post(`/templates/${r.id}/publish`);
      qc.invalidateQueries({ queryKey: ["templates"] }); qc.invalidateQueries({ queryKey: ["template", r.id] });
      if (publish) nav(`/templates/${r.id}`);
      else if (!id) nav(`/templates/${r.id}/edit`, { replace: true });
      else setSaved("Draft saved");
    } catch (e) { setErr(e); window.scrollTo({ top: 0 }); }
  }

  return (
    <>
      <div className="topbar">
        <div><div className="small"><Link to="/templates">Templates</Link> / {id ? "Edit draft" : "New template"}</div>
          <h1>{t.name || "Untitled template"}</h1><div className="muted">{t.sections.length} sections · {totalQ} questions</div></div>
        <div className="row"><button className="btn" onClick={() => save(false)}>Save draft</button>
          <button className="btn primary" onClick={() => save(true)}>Save and publish</button></div>
      </div>
      <ErrorBox error={err} />
      {saved && <div className="success">{saved}</div>}

      <div className="grid g2 mb">
        <div className="card">
          <h2>Details</h2>
          <div className="form-grid">
            <label className="field">Template code<input value={t.code} disabled={!!id} placeholder="e.g. RETAIL-STD" onChange={(e) => set({ code: e.target.value.toUpperCase().replace(/[^A-Z0-9_-]/g, "") })} /></label>
            <label className="field">Name<input value={t.name} onChange={(e) => set({ name: e.target.value })} /></label>
            <label className="field">Audit type<input value={t.audit_type} onChange={(e) => set({ audit_type: e.target.value })} /></label>
            <label className="field">Client<select value={t.client_id || ""} onChange={(e) => set({ client_id: e.target.value || null })}>
              <option value="">All clients (reusable)</option>{clients.data?.map((c: any) => <option key={c.id} value={c.id}>{c.name}</option>)}</select></label>
            <label className="field full">Description<input value={t.description} onChange={(e) => set({ description: e.target.value })} /></label>
            <label className="field full">Instructions shown to the auditor<textarea rows={3} value={t.instructions} onChange={(e) => set({ instructions: e.target.value })} /></label>
          </div>
        </div>
        <div className="card">
          <h2>Rules</h2>
          <div className="form-grid">
            <Check label="Check location (geofence)" v={t.settings.geofence_enabled} on={(v) => set({ settings: { ...t.settings, geofence_enabled: v } })} />
            <label className="field">Allowed radius (m)<input type="number" min={10} value={t.settings.geofence_radius_m} onChange={(e) => set({ settings: { ...t.settings, geofence_radius_m: +e.target.value } })} /></label>
            <Check label="Block start outside radius (otherwise warn)" v={t.settings.geofence_block_start} on={(v) => set({ settings: { ...t.settings, geofence_block_start: v } })} />
            <Check label="Camera-only photos (no gallery)" v={t.settings.camera_only} on={(v) => set({ settings: { ...t.settings, camera_only: v, allow_gallery: !v } })} />
            <label className="field">Pass mark (%)<input type="number" min={0} max={100} value={t.settings.pass_threshold_pct} onChange={(e) => set({ settings: { ...t.settings, pass_threshold_pct: +e.target.value } })} /></label>
            <label className="field">Expected duration (min)<input type="number" min={5} value={t.settings.expected_duration_min} onChange={(e) => set({ settings: { ...t.settings, expected_duration_min: +e.target.value } })} /></label>
            <Check label="Any critical failure fails the audit" v={t.settings.critical_failure_fails_audit} on={(v) => set({ settings: { ...t.settings, critical_failure_fails_audit: v } })} />
          </div>
        </div>
      </div>

      {t.sections.map((s, si) => (
        <div className="card mb" key={s._k}>
          <div className="row" style={{ justifyContent: "space-between" }}>
            <div className="row" style={{ flex: 1 }}>
              <input style={{ fontWeight: 700, fontSize: 15, flex: 1, minWidth: 200 }} value={s.title} onChange={(e) => setS(si, { title: e.target.value })} aria-label="Section title" />
              <label className="row small">Weight <input type="number" step="0.5" min={0} style={{ width: 70 }} value={s.weight} onChange={(e) => setS(si, { weight: +e.target.value })} /></label>
            </div>
            <div className="row">
              <button className="btn sm" onClick={() => set({ sections: move(t.sections, si, -1) })} aria-label="Move section up">↑</button>
              <button className="btn sm" onClick={() => set({ sections: move(t.sections, si, 1) })} aria-label="Move section down">↓</button>
              <button className="btn sm danger" disabled={t.sections.length === 1} onClick={() => confirm(`Delete section "${s.title}"?`) && set({ sections: t.sections.filter((_, i) => i !== si) })}>Delete section</button>
            </div>
          </div>
          <div style={{ marginTop: 10 }}>
            {s.questions.map((q, qi) => (
              <div key={q._k} className="q">
                <div className="row" style={{ cursor: "pointer" }} onClick={() => setOpen(open === q._k ? null : q._k)}>
                  <span className="muted small" style={{ width: 60 }}>{q.code}</span>
                  <span style={{ flex: 1 }}>{q.text || <i className="muted">New question</i>}</span>
                  <span className="small muted">{TYPES.find((x) => x[0] === q.type)?.[1]}{q.max_score ? ` · ${q.max_score} pts` : ""}{q.is_critical ? " · critical" : ""}</span>
                  <button className="btn sm" onClick={(e) => { e.stopPropagation(); setS(si, { questions: move(s.questions, qi, -1) }); }} aria-label="Move up">↑</button>
                  <button className="btn sm" onClick={(e) => { e.stopPropagation(); setS(si, { questions: move(s.questions, qi, 1) }); }} aria-label="Move down">↓</button>
                  <button className="btn sm" onClick={(e) => { e.stopPropagation(); const c = { ...structuredClone(q), _k: key(), code: q.code + "-copy" };
                    setS(si, { questions: [...s.questions.slice(0, qi + 1), c, ...s.questions.slice(qi + 1)] }); setOpen(c._k); }}>Copy</button>
                  <button className="btn sm danger" onClick={(e) => { e.stopPropagation(); setS(si, { questions: s.questions.filter((_, i) => i !== qi) }); }}>Delete</button>
                </div>
                {open === q._k && <QuestionEditor q={q} onChange={(p) => setQ(si, qi, p)} />}
              </div>
            ))}
          </div>
          <button className="btn sm" style={{ marginTop: 10 }} onClick={() => { const nq = newQuestion(`Q${si + 1}.${s.questions.length + 1}`); setS(si, { questions: [...s.questions, nq] }); setOpen(nq._k); }}>+ Add question</button>
        </div>
      ))}
      <button className="btn" onClick={() => set({ sections: [...t.sections, { _k: key(), title: `Section ${t.sections.length + 1}`, weight: 1, questions: [] }] })}>+ Add section</button>
    </>
  );
}

function Check({ label, v, on }: { label: string; v: boolean; on: (v: boolean) => void }) {
  return <label className="row small" style={{ fontWeight: 500 }}><input type="checkbox" checked={!!v} onChange={(e) => on(e.target.checked)} />{label}</label>;
}

function QuestionEditor({ q, onChange }: { q: Q; onChange: (p: Partial<Q>) => void }) {
  const ev = q.evidence || {};
  const setEv = (p: any) => onChange({ evidence: { ...ev, ...p } });
  const cfg = q.config || {};
  const opts: Opt[] = cfg.options || [];
  const setOpts = (o: Opt[]) => onChange({ config: { ...cfg, options: o } });
  const pc = q.pass_condition || {};
  const evidenceOnly = ["photo", "multi_photo", "voice"].includes(q.type);
  const changeType = (type: string) => {
    const patch: Partial<Q> = { type, pass_condition: {}, scoring: {}, config: {} };
    if (["multiple_choice", "dropdown"].includes(type)) patch.config = { options: [{ value: "a", label: "Option A", score: 10 }, { value: "b", label: "Option B", score: 0 }] };
    if (type === "rating") patch.config = { min: 1, max: 5 };
    if (["text", "datetime", "photo", "multi_photo", "voice", "observation"].includes(type)) patch.max_score = 0;
    if (type === "multi_photo") patch.evidence = { ...ev, photo_required: true, min_photos: 2 };
    if (type === "photo") patch.evidence = { ...ev, photo_required: true, min_photos: 1 };
    if (type === "voice") patch.evidence = { ...ev, voice_required: true };
    onChange(patch);
  };
  return (
    <div className="form-grid" style={{ background: "#f8fafd", padding: 14, borderRadius: 8, marginTop: 10 }}>
      <label className="field">Code<input value={q.code} onChange={(e) => onChange({ code: e.target.value })} /></label>
      <label className="field">Type<select value={q.type} onChange={(e) => changeType(e.target.value)}>{TYPES.map(([v, l]) => <option key={v} value={v}>{l}</option>)}</select></label>
      <label className="field full">Question<textarea rows={2} value={q.text} onChange={(e) => onChange({ text: e.target.value })} /></label>
      <label className="field full">Help text for the auditor<input value={q.help_text || ""} onChange={(e) => onChange({ help_text: e.target.value })} /></label>

      {["multiple_choice", "dropdown"].includes(q.type) && <div className="field full">Options (score per option)
        {opts.map((o, i) => <div className="row" key={i} style={{ fontWeight: 400 }}>
          <input placeholder="Label" value={o.label} onChange={(e) => setOpts(opts.map((x, j) => (j === i ? { ...x, label: e.target.value, value: x.value || e.target.value.toLowerCase().replace(/\W+/g, "_") } : x)))} style={{ flex: 2 }} />
          <input placeholder="Value" value={o.value} onChange={(e) => setOpts(opts.map((x, j) => (j === i ? { ...x, value: e.target.value } : x)))} style={{ flex: 1 }} />
          <input type="number" placeholder="Score" value={o.score ?? ""} onChange={(e) => setOpts(opts.map((x, j) => (j === i ? { ...x, score: e.target.value === "" ? undefined : +e.target.value } : x)))} style={{ width: 80 }} />
          <label className="row small"><input type="checkbox" checked={(pc.in || []).includes(o.value)} onChange={(e) => {
            const cur: string[] = pc.in || []; const next = e.target.checked ? [...cur, o.value] : cur.filter((x) => x !== o.value);
            onChange({ pass_condition: next.length ? { in: next } : {} }); }} />passes</label>
          <button className="btn sm danger" onClick={() => setOpts(opts.filter((_, j) => j !== i))}>✕</button></div>)}
        <div className="row"><button className="btn sm" onClick={() => setOpts([...opts, { value: `opt${opts.length + 1}`, label: "", score: 0 }])}>+ Option</button>
          {q.type === "multiple_choice" && <label className="row small" style={{ fontWeight: 400 }}><input type="checkbox" checked={!!cfg.multi} onChange={(e) => onChange({ config: { ...cfg, multi: e.target.checked } })} />Allow several answers</label>}</div></div>}

      {q.type === "rating" && <>
        <label className="field">Scale from<input type="number" value={cfg.min ?? 1} onChange={(e) => onChange({ config: { ...cfg, min: +e.target.value } })} /></label>
        <label className="field">Scale to<input type="number" value={cfg.max ?? 5} onChange={(e) => onChange({ config: { ...cfg, max: +e.target.value } })} /></label></>}
      {q.type === "numeric" && <label className="field">Unit<input value={cfg.unit || ""} onChange={(e) => onChange({ config: { ...cfg, unit: e.target.value } })} /></label>}

      {q.type === "yes_no" && <label className="field">Passing answer<select value={pc.equals ?? "yes"} onChange={(e) => onChange({ pass_condition: { equals: e.target.value } })}>
        <option value="yes">Yes</option><option value="no">No</option></select></label>}
      {["rating", "numeric"].includes(q.type) && <>
        <label className="field">Passes if at least<input type="number" value={pc.min ?? ""} onChange={(e) => onChange({ pass_condition: { ...pc, min: e.target.value === "" ? undefined : +e.target.value } })} /></label>
        <label className="field">Passes if at most<input type="number" value={pc.max ?? ""} onChange={(e) => onChange({ pass_condition: { ...pc, max: e.target.value === "" ? undefined : +e.target.value } })} /></label></>}

      {!evidenceOnly && q.type !== "observation" && <>
        <label className="field">Maximum score<input type="number" min={0} value={q.max_score} onChange={(e) => onChange({ max_score: +e.target.value })} /></label>
        <label className="field">Weight<input type="number" min={0} step="0.5" value={q.weight} onChange={(e) => onChange({ weight: +e.target.value })} /></label>
        <label className="field">Negative marks if failed<input type="number" min={0} value={q.negative_marks} onChange={(e) => onChange({ negative_marks: +e.target.value })} /></label></>}

      <div className="field full">Settings
        <div className="row" style={{ fontWeight: 400, color: "var(--text)" }}>
          <Check label="Mandatory" v={q.is_mandatory} on={(v) => onChange({ is_mandatory: v })} />
          <Check label="Allow Not applicable" v={q.allow_na} on={(v) => onChange({ allow_na: v })} />
          <Check label="Critical (failure flagged)" v={q.is_critical} on={(v) => onChange({ is_critical: v })} />
          <Check label="Remarks required" v={ev.remarks_required} on={(v) => setEv({ remarks_required: v })} />
        </div></div>
      <div className="field full">Evidence
        <div className="row" style={{ fontWeight: 400, color: "var(--text)" }}>
          <Check label="Photo required" v={ev.photo_required} on={(v) => setEv({ photo_required: v, min_photos: v ? ev.min_photos || 1 : 0 })} />
          {(ev.photo_required || ["photo", "multi_photo"].includes(q.type)) && <label className="row small">Min photos <input type="number" min={1} style={{ width: 60 }} value={ev.min_photos || 1} onChange={(e) => setEv({ min_photos: +e.target.value })} /></label>}
          {(ev.photo_required || ["photo", "multi_photo"].includes(q.type)) && <label className="row small">Max <input type="number" min={1} style={{ width: 60 }} value={ev.max_photos || ""} onChange={(e) => setEv({ max_photos: e.target.value ? +e.target.value : undefined })} /></label>}
          <Check label="Photo required if it fails" v={ev.photo_on_fail} on={(v) => setEv({ photo_on_fail: v })} />
          <Check label="Voice recording required" v={ev.voice_required} on={(v) => setEv({ voice_required: v })} />
          <Check label="Camera only" v={ev.camera_only} on={(v) => setEv({ camera_only: v })} />
        </div></div>
      <label className="field full">What should AI check in the photos? (used in Phase 3)<input value={q.ai_guidance || ""} placeholder="e.g. shelves fully stocked, no gaps, price tags visible" onChange={(e) => onChange({ ai_guidance: e.target.value })} /></label>
    </div>
  );
}
