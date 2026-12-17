import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";
import { CalendarClock, User } from "lucide-react";
import { api, auth } from "../lib/api";
import { fmtDate } from "../lib/format";
import { ErrorBox, Modal } from "../components/ui";
import { PageHead, Skeleton, useToast } from "../components/system";

const COLS = [
  { key: "open", label: "Open" }, { key: "in_progress", label: "In progress" },
  { key: "done", label: "Done" }, { key: "verified", label: "Verified" },
];
const PRI: Record<string, string> = { critical: "b-bad", high: "b-bad", medium: "b-warn", low: "b-neutral" };
const NEXT: Record<string, string> = { open: "in_progress", in_progress: "done", done: "verified" };
const NEXT_LABEL: Record<string, string> = { open: "Start", in_progress: "Mark done", done: "Verify" };

export default function ActionsPage() {
  const qc = useQueryClient();
  const toast = useToast();
  const [clientId, setClientId] = useState("");
  const [edit, setEdit] = useState<any>(null);
  const clients = useQuery({ queryKey: ["clients"], queryFn: () => api.get("/clients") });
  const q = useQuery({ queryKey: ["actions", clientId], queryFn: () => api.get("/actions", { client_id: clientId, status: "open,in_progress,done,verified" }) });
  const canEdit = auth.can("audits.review");
  const move = useMutation({
    mutationFn: ({ id, status }: { id: string; status: string }) => api.patch(`/actions/${id}`, { status }),
    onSuccess: () => { qc.invalidateQueries({ queryKey: ["actions"] }); toast("success", "Action updated"); },
    onError: (e: any) => toast("error", e.message),
  });
  const items: any[] = q.data ?? [];
  const overdue = items.filter((a) => a.is_overdue).length;
  return (
    <>
      <PageHead title="Corrective action planner" sub="Fixes raised from failed questions and findings, tracked to closure">
        <select value={clientId} onChange={(e) => setClientId(e.target.value)}><option value="">All clients</option>
          {clients.data?.map((c: any) => <option key={c.id} value={c.id}>{c.name}</option>)}</select>
      </PageHead>
      <ErrorBox error={q.error} />
      <div className="row mb small muted">
        <span>{items.length} actions</span><span>·</span><span style={{ color: overdue ? "var(--bad)" : undefined }}>{overdue} overdue</span>
        <span>·</span><span>Create actions from an audit's page with “Create actions from failed questions”.</span>
      </div>
      {q.isLoading ? <div className="kanban">{COLS.map((c) => <div key={c.key} className="kanban-col"><Skeleton h={120} /></div>)}</div> :
      <div className="kanban">
        {COLS.map((c) => {
          const col = items.filter((a) => a.status === c.key);
          return <div key={c.key} className="kanban-col">
            <div className="col-head"><b>{c.label}</b><span className="badge b-neutral">{col.length}</span></div>
            {!col.length && <div className="empty small">Nothing here</div>}
            {col.map((a) => <div key={a.id} className="card k-card interactive" onClick={() => setEdit(a)}>
              <div className="row" style={{ justifyContent: "space-between" }}><span className={`badge ${PRI[a.priority]}`}>{a.priority}</span>
                <Link className="small mono" to={`/audits/${a.audit_id}`} onClick={(e) => e.stopPropagation()}>{a.audit_code}</Link></div>
              <div style={{ margin: "8px 0", fontWeight: 600 }}>{a.title}</div>
              <div className="small muted">{a.location_name} · {a.client_name}</div>
              <div className="row small" style={{ marginTop: 8, justifyContent: "space-between" }}>
                <span style={{ color: a.is_overdue ? "var(--bad)" : "var(--text-2)" }}><CalendarClock size={13} style={{ verticalAlign: -2 }} /> {a.due_date ? fmtDate(a.due_date) : "No due date"}</span>
                <span className="muted"><User size={13} style={{ verticalAlign: -2 }} /> {a.owner_name || "Unassigned"}</span>
              </div>
              {canEdit && NEXT[a.status] && <button className="btn sm" style={{ marginTop: 10, width: "100%" }} disabled={move.isPending}
                onClick={(e) => { e.stopPropagation(); move.mutate({ id: a.id, status: NEXT[a.status] }); }}>{NEXT_LABEL[a.status]}</button>}
            </div>)}
          </div>;
        })}
      </div>}
      {edit && <EditAction a={edit} canEdit={canEdit} onClose={() => setEdit(null)} />}
    </>
  );
}

function EditAction({ a, canEdit, onClose }: { a: any; canEdit: boolean; onClose: () => void }) {
  const qc = useQueryClient();
  const toast = useToast();
  const [f, setF] = useState({ owner_name: a.owner_name ?? "", owner_contact: a.owner_contact ?? "", due_date: a.due_date ? a.due_date.slice(0, 10) : "",
    priority: a.priority, status: a.status, resolution_note: a.resolution_note ?? "", description: a.description ?? "" });
  const [err, setErr] = useState<unknown>(null);
  async function save() {
    try {
      await api.patch(`/actions/${a.id}`, { ...f, due_date: f.due_date ? new Date(`${f.due_date}T18:00`).toISOString() : null });
      qc.invalidateQueries({ queryKey: ["actions"] }); toast("success", "Action saved"); onClose();
    } catch (e) { setErr(e); }
  }
  const set = (k: string, v: string) => setF({ ...f, [k]: v });
  return (
    <Modal title={a.title} onClose={onClose}>
      <div className="small muted mb">{a.audit_code} · {a.location_name}{a.question_code ? ` · question ${a.question_code}` : ""}</div>
      <ErrorBox error={err} />
      <div className="form-grid">
        <label className="field full">Description<textarea rows={2} value={f.description} disabled={!canEdit} onChange={(e) => set("description", e.target.value)} /></label>
        <label className="field">Owner<input value={f.owner_name} disabled={!canEdit} onChange={(e) => set("owner_name", e.target.value)} placeholder="Store manager" /></label>
          <label className="field">Owner contact<input value={f.owner_contact} disabled={!canEdit} onChange={(e) => set("owner_contact", e.target.value)} /></label>
        <label className="field">Due date<input type="date" value={f.due_date} disabled={!canEdit} onChange={(e) => set("due_date", e.target.value)} /></label>
          <label className="field">Priority<select value={f.priority} disabled={!canEdit} onChange={(e) => set("priority", e.target.value)}>{["low", "medium", "high", "critical"].map((p) => <option key={p}>{p}</option>)}</select></label>
          <label className="field">Status<select value={f.status} disabled={!canEdit} onChange={(e) => set("status", e.target.value)}>{[...COLS.map((c) => c.key), "cancelled"].map((p) => <option key={p} value={p}>{p.replace("_", " ")}</option>)}</select></label>
        <label className="field full">Resolution note<textarea rows={2} value={f.resolution_note} disabled={!canEdit} onChange={(e) => set("resolution_note", e.target.value)} /></label>
      </div>
      <div className="row" style={{ justifyContent: "flex-end", marginTop: 16 }}><button className="btn" onClick={onClose}>Close</button>{canEdit && <button className="btn primary" onClick={save}>Save</button>}</div>
    </Modal>
  );
}
