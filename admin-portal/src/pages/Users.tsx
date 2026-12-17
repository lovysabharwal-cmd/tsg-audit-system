import { useQuery, useQueryClient } from "@tanstack/react-query";
import { FormEvent, useState } from "react";
import { api, auth } from "../lib/api";
import { fmtDateTime, pct } from "../lib/format";
import { ErrorBox, Modal, Pager } from "../components/ui";

export default function UsersPage() {
  const qc = useQueryClient();
  const [f, setF] = useState({ q: "", role: "", active: "" });
  const [page, setPage] = useState(1);
  const [edit, setEdit] = useState<any | null>(null);
  const [perf, setPerf] = useState<any | null>(null);
  const roles = useQuery({ queryKey: ["roles"], queryFn: () => api.get("/roles") });
  const q = useQuery({ queryKey: ["users", f, page], queryFn: () => api.get("/users", { ...f, page, page_size: 25 }) });
  const refresh = () => qc.invalidateQueries({ queryKey: ["users"] });
  return (
    <>
      <div className="topbar"><div><h1>Users & auditors</h1><div className="muted">Accounts, roles, regions and auditor performance</div></div>
        {auth.can("users.manage") && <button className="btn primary" onClick={() => setEdit({ role_code: "auditor" })}>Add user</button>}</div>
      <div className="filters">
        <input placeholder="Search name, email, mobile, ID" value={f.q} onChange={(e) => { setF({ ...f, q: e.target.value }); setPage(1); }} />
        <select value={f.role} onChange={(e) => setF({ ...f, role: e.target.value })}><option value="">All roles</option>{roles.data?.map((r: any) => <option key={r.id} value={r.code}>{r.name}</option>)}</select>
        <select value={f.active} onChange={(e) => setF({ ...f, active: e.target.value })}><option value="">Active and inactive</option><option value="true">Active</option><option value="false">Inactive</option></select>
      </div>
      <ErrorBox error={q.error} />
      <div className="card table-card"><table>
        <thead><tr><th>User</th><th>ID</th><th>Role</th><th>Region</th><th>Contact</th><th>Last login</th><th>Status</th><th></th></tr></thead>
        <tbody>{q.data?.items.map((u: any) => <tr key={u.id}><td><b>{u.full_name}</b></td><td className="small">{u.user_code}</td><td className="small">{u.role_name}</td><td className="small">{u.region_name || "—"}</td>
          <td className="small">{u.email}<div className="muted">{u.phone}</div></td><td className="small">{fmtDateTime(u.last_login_at)}</td>
          <td>{u.is_active ? <span className="badge b-good">Active</span> : <span className="badge b-neutral">Inactive</span>}</td>
          <td className="nowrap">{u.role_code === "auditor" && <button className="btn sm" onClick={() => setPerf(u)}>Performance</button>} {auth.can("users.manage") && <button className="btn sm" onClick={() => setEdit(u)}>Edit</button>}</td></tr>)}</tbody></table>
        {q.data && <Pager page={page} pageSize={25} total={q.data.total} onPage={setPage} />}</div>
      {edit && <UserModal user={edit} roles={roles.data || []} onClose={() => setEdit(null)} onSaved={() => { setEdit(null); refresh(); }} />}
      {perf && <PerfModal user={perf} onClose={() => setPerf(null)} />}
    </>
  );
}

function UserModal({ user, roles, onClose, onSaved }: any) {
  const [f, setF] = useState<any>({ full_name: "", email: "", phone: "", region_id: "", client_id: "", password: "", is_active: true, ...user });
  const [err, setErr] = useState<unknown>(null);
  const regions = useQuery({ queryKey: ["regions"], queryFn: () => api.get("/regions") });
  const clients = useQuery({ queryKey: ["clients"], queryFn: () => api.get("/clients") });
  const set = (k: string, v: unknown) => setF({ ...f, [k]: v });
  async function save(e: FormEvent) {
    e.preventDefault();
    const body: any = { full_name: f.full_name, email: f.email, phone: f.phone || null, role_code: f.role_code, region_id: f.region_id || null, client_id: f.client_id || null };
    try {
      if (user.id) await api.patch(`/users/${user.id}`, { ...body, is_active: f.is_active, ...(f.password ? { password: f.password } : {}) });
      else await api.post("/users", { ...body, password: f.password });
      onSaved();
    } catch (x) { setErr(x); }
  }
  return (
    <Modal title={user.id ? `Edit ${user.full_name}` : "Add user"} onClose={onClose}>
      <ErrorBox error={err} />
      <form className="form-grid" onSubmit={save}>
        <label className="field">Full name<input required value={f.full_name} onChange={(e) => set("full_name", e.target.value)} /></label>
        <label className="field">Role<select value={f.role_code} onChange={(e) => set("role_code", e.target.value)}>{roles.map((r: any) => <option key={r.id} value={r.code}>{r.name}</option>)}</select></label>
        <label className="field">Email<input type="email" required value={f.email} onChange={(e) => set("email", e.target.value)} /></label>
        <label className="field">Mobile number<input value={f.phone || ""} onChange={(e) => set("phone", e.target.value)} placeholder="10-digit mobile" /></label>
        <label className="field">Region<select value={f.region_id || ""} onChange={(e) => set("region_id", e.target.value)}><option value="">—</option>{regions.data?.map((r: any) => <option key={r.id} value={r.id}>{r.name}</option>)}</select></label>
        {f.role_code === "client_admin" && <label className="field">Client<select required value={f.client_id || ""} onChange={(e) => set("client_id", e.target.value)}><option value="">Choose…</option>{clients.data?.map((c: any) => <option key={c.id} value={c.id}>{c.name}</option>)}</select></label>}
        <label className="field">{user.id ? "New password (leave blank to keep)" : "Initial password"}<input type="password" required={!user.id} value={f.password} onChange={(e) => set("password", e.target.value)} autoComplete="new-password" /></label>
        {user.id && <label className="field">Status<span className="row" style={{ fontWeight: 400, color: "var(--text)" }}><input type="checkbox" checked={f.is_active} onChange={(e) => set("is_active", e.target.checked)} /> Active (unticking logs the user out everywhere)</span></label>}
        <div className="full row" style={{ justifyContent: "flex-end" }}><button type="button" className="btn" onClick={onClose}>Cancel</button><button className="btn primary">Save</button></div>
      </form>
    </Modal>
  );
}

function PerfModal({ user, onClose }: any) {
  const q = useQuery({ queryKey: ["perf", user.id], queryFn: () => api.get(`/users/${user.id}/performance`) });
  const p = q.data;
  return (
    <Modal title={`${user.full_name} · performance`} onClose={onClose}>
      {p && <div className="grid g2">
        <div><dl className="kv"><dt>Total audits</dt><dd>{p.total}</dd><dt>Average score</dt><dd>{pct(p.average_score_pct)}</dd><dt>Submitted on time</dt><dd>{pct(p.on_time_pct)}</dd>
          <dt>Location exceptions</dt><dd>{p.location_exceptions}</dd><dt>Returned / rejected</dt><dd>{p.returned_or_rejected}</dd></dl></div>
        <div><h3>By status</h3>{Object.entries(p.by_status).map(([k, v]) => <div key={k} className="row small" style={{ justifyContent: "space-between" }}><span>{k.replace("_", " ")}</span><b>{v as number}</b></div>)}</div>
      </div>}
    </Modal>
  );
}
