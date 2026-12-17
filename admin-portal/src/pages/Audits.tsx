import { useQuery, useQueryClient } from "@tanstack/react-query";
import { FormEvent, useEffect, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { api, auth, download } from "../lib/api";
import { fmtDate, fmtDateTime, pct, STATUS_LABEL } from "../lib/format";
import { ErrorBox, Modal, Pager, ResultBadge, StatusBadge } from "../components/ui";
import { PageHead, useToast } from "../components/system";
import { Download, Plus } from "lucide-react";

const MODES = {
  assignments: { title: "Audit assignments", sub: "Assigned and returned audits waiting for field work", status: "assigned,returned" },
  all: { title: "Audit management", sub: "Every assignment and its progress", status: "" },
  review: { title: "Review queue", sub: "Submitted audits waiting for review and approval", status: "submitted,under_review" },
  reports: { title: "Approved reports", sub: "Approved audits and their reports", status: "approved" },
};

export default function AuditsPage({ mode = "all" }: { mode?: keyof typeof MODES }) {
  const m = MODES[mode];
  const [params, setParams] = useSearchParams();
  const toast = useToast();
  const [f, setF] = useState({ status: m.status, client_id: "", q: params.get("q") ?? "", overdue: params.get("overdue") === "1", date_from: "", date_to: "" });
  const [page, setPage] = useState(1);
  const urlQ = params.get("q");
  useEffect(() => { if (urlQ !== null) { setF((x) => ({ ...x, q: urlQ })); setPage(1); } }, [urlQ]);
  const nav = useNavigate();
  const clients = useQuery({ queryKey: ["clients"], queryFn: () => api.get("/clients") });
  const q = useQuery({ queryKey: ["audits", mode, f, page], queryFn: () => api.get("/audits", { ...f, overdue: f.overdue || undefined, page, page_size: 25 }) });
  const set = (k: string, v: unknown) => { setF({ ...f, [k]: v }); setPage(1); };

  return (
    <>
      <PageHead title={m.title} sub={m.sub}>
          {auth.can("data.export") && <button className="btn" onClick={() => download("/audits".replace("/audits", "/exports/audits"), { client_id: f.client_id, status: f.status, date_from: f.date_from, date_to: f.date_to }, `tsg-audits-${new Date().toISOString().slice(0, 10)}.xlsx`).then(() => toast("success", "Excel export downloaded")).catch((e) => toast("error", e.message))}><Download size={16} />Export to Excel</button>}
          {auth.can("audits.assign") && (mode === "all" || mode === "assignments") && <button className="btn primary" onClick={() => setParams({ new: "1" })}><Plus size={16} />New assignment</button>}
      </PageHead>
      <div className="filters">
        <input placeholder="Search audit ID or store" value={f.q} onChange={(e) => set("q", e.target.value)} />
        {mode === "all" && <select value={f.status} onChange={(e) => set("status", e.target.value)}>
          <option value="">All statuses</option>{Object.entries(STATUS_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>}
        <select value={f.client_id} onChange={(e) => set("client_id", e.target.value)}>
          <option value="">All clients</option>{clients.data?.map((c: any) => <option key={c.id} value={c.id}>{c.name}</option>)}</select>
        <label className="row small">From <input type="date" value={f.date_from} onChange={(e) => set("date_from", e.target.value)} /></label>
        <label className="row small">To <input type="date" value={f.date_to} onChange={(e) => set("date_to", e.target.value)} /></label>
        {mode === "all" && <label className="row small"><input type="checkbox" checked={f.overdue} onChange={(e) => set("overdue", e.target.checked)} /> Overdue only</label>}
      </div>
      <ErrorBox error={q.error} />
      <div className="card table-card">
        <table>
          <thead><tr><th>Audit ID</th><th>Client / location</th><th>Type</th><th>Auditor</th><th>Scheduled</th><th>Deadline</th><th>Status</th><th className="right">Score</th></tr></thead>
          <tbody>
            {q.data?.items.map((a: any) => (
              <tr key={a.id} className="click" onClick={() => nav(`/audits/${a.id}`)}>
                <td className="nowrap"><b>{a.audit_code}</b>{a.priority !== "normal" && <div className="small muted">{a.priority} priority</div>}</td>
                <td>{a.location_name}<div className="small muted">{a.client_name}{a.brand_name ? ` · ${a.brand_name}` : ""} · {a.city}</div></td>
                <td className="small">{a.audit_type}</td>
                <td className="small">{a.auditors.map((x: any) => x.full_name).join(", ")}</td>
                <td className="nowrap small">{fmtDate(a.scheduled_date)}</td>
                <td className="nowrap small" style={{ color: a.is_overdue ? "var(--bad)" : undefined }}>{fmtDateTime(a.due_at)}{a.is_overdue && <div><b>Overdue</b></div>}</td>
                <td><StatusBadge status={a.status} />{a.has_location_exception && <div className="small" style={{ color: "var(--warn)", marginTop: 4 }}>⚠ Location exception</div>}</td>
                <td className="right nowrap">{pct(a.score_pct)} <ResultBadge result={a.result} /></td>
              </tr>
            ))}
          </tbody>
        </table>
        {q.data && !q.data.items.length && <div className="empty">No audits match these filters</div>}
        {q.data && <Pager page={page} pageSize={25} total={q.data.total} onPage={setPage} />}
      </div>
      {params.get("new") && <AssignModal onClose={() => setParams({})} />}
    </>
  );
}

function AssignModal({ onClose }: { onClose: () => void }) {
  const qc = useQueryClient();
  const toast = useToast();
  const [clientId, setClientId] = useState("");
  const [form, setForm] = useState({ location_id: "", template_id: "", auditor_ids: [] as string[], scheduled_date: new Date().toISOString().slice(0, 10), due: "", instructions: "", priority: "normal" });
  const [err, setErr] = useState<unknown>(null);
  const clients = useQuery({ queryKey: ["clients"], queryFn: () => api.get("/clients") });
  const locs = useQuery({ queryKey: ["locations", clientId], queryFn: () => api.get("/locations", { client_id: clientId, page_size: 500 }), enabled: !!clientId });
  const tpls = useQuery({ queryKey: ["templates", "published", clientId], queryFn: () => api.get("/templates", { status: "published", client_id: clientId }), enabled: !!clientId });
  const auditors = useQuery({ queryKey: ["auditors"], queryFn: () => api.get("/users", { role: "auditor", active: true, page_size: 200 }) });

  async function submit(e: FormEvent) {
    e.preventDefault(); setErr(null);
    try {
      const due = form.due || `${form.scheduled_date}T18:00`;
      const created: any = await api.post("/audits", { location_id: form.location_id, template_id: form.template_id, auditor_ids: form.auditor_ids,
        scheduled_date: form.scheduled_date, due_at: new Date(due).toISOString(), instructions: form.instructions || null, priority: form.priority });
      qc.invalidateQueries({ queryKey: ["audits"] }); qc.invalidateQueries({ queryKey: ["dashboard"] });
      toast("success", `Audit ${created?.audit_code ?? ""} assigned`);
      onClose();
    } catch (x) { setErr(x); }
  }
  const toggle = (id: string) => setForm({ ...form, auditor_ids: form.auditor_ids.includes(id) ? form.auditor_ids.filter((x) => x !== id) : [...form.auditor_ids, id] });

  return (
    <Modal title="New audit assignment" onClose={onClose}>
      <ErrorBox error={err} />
      <form className="form-grid" onSubmit={submit}>
        <label className="field">Client<select required value={clientId} onChange={(e) => { setClientId(e.target.value); setForm({ ...form, location_id: "", template_id: "" }); }}>
          <option value="">Choose…</option>{clients.data?.map((c: any) => <option key={c.id} value={c.id}>{c.name}</option>)}</select></label>
        <label className="field">Store / dealer<select required value={form.location_id} onChange={(e) => setForm({ ...form, location_id: e.target.value })} disabled={!clientId}>
          <option value="">Choose…</option>{locs.data?.items.map((l: any) => <option key={l.id} value={l.id}>{l.name} ({l.code})</option>)}</select></label>
        <label className="field full">Audit template<select required value={form.template_id} onChange={(e) => setForm({ ...form, template_id: e.target.value })} disabled={!clientId}>
          <option value="">Choose…</option>{tpls.data?.map((t: any) => <option key={t.id} value={t.id}>{t.name} v{t.version} · {t.question_count} questions</option>)}</select></label>
        <label className="field">Scheduled date<input type="date" required value={form.scheduled_date} onChange={(e) => setForm({ ...form, scheduled_date: e.target.value })} /></label>
        <label className="field">Submission deadline<input type="datetime-local" value={form.due} onChange={(e) => setForm({ ...form, due: e.target.value })} /><span className="small muted" style={{ fontWeight: 400 }}>Defaults to 6 PM on the scheduled date</span></label>
        <div className="field full">Auditors (first selected is the lead)
          <div className="row" style={{ fontWeight: 400 }}>{auditors.data?.items.map((u: any) => (
            <label key={u.id} className="row small" style={{ border: "1px solid var(--border)", borderRadius: 8, padding: "4px 8px", color: "var(--text)" }}>
              <input type="checkbox" checked={form.auditor_ids.includes(u.id)} onChange={() => toggle(u.id)} />{u.full_name} <span className="muted">{u.region_name ?? ""}</span></label>))}</div></div>
        <label className="field">Priority<select value={form.priority} onChange={(e) => setForm({ ...form, priority: e.target.value })}>{["low", "normal", "high", "urgent"].map((p) => <option key={p}>{p}</option>)}</select></label>
        <label className="field full">Instructions for the auditor<textarea rows={3} value={form.instructions} onChange={(e) => setForm({ ...form, instructions: e.target.value })} /></label>
        <div className="full row" style={{ justifyContent: "flex-end" }}><button type="button" className="btn" onClick={onClose}>Cancel</button><button className="btn primary" disabled={!form.auditor_ids.length}>Assign audit</button></div>
      </form>
    </Modal>
  );
}
