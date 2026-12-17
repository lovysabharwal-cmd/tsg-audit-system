import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { api, auth } from "../lib/api";
import { ErrorBox, Modal } from "../components/ui";

export default function RolesPage() {
  const qc = useQueryClient();
  const roles = useQuery({ queryKey: ["roles"], queryFn: () => api.get("/roles") });
  const perms = useQuery({ queryKey: ["permissions"], queryFn: () => api.get("/permissions") });
  const [draft, setDraft] = useState<Record<string, Set<string>>>({});
  const [err, setErr] = useState<unknown>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);
  const editable = auth.can("roles.manage");
  if (!roles.data || !perms.data) return <ErrorBox error={roles.error || perms.error} />;
  const cur = (r: any) => draft[r.id] ?? new Set<string>(r.permissions);
  const toggle = (r: any, p: string) => {
    if (!editable || r.code === "super_admin") return;
    const s = new Set(cur(r)); s.has(p) ? s.delete(p) : s.add(p); setDraft({ ...draft, [r.id]: s });
  };
  const dirty = Object.keys(draft);
  async function save() {
    setErr(null); setMsg(null);
    try {
      for (const id of dirty) { const r = roles.data.find((x: any) => x.id === id); await api.put(`/roles/${id}`, { code: r.code, name: r.name, permissions: [...draft[id]] }); }
      setDraft({}); setMsg("Permissions saved. They apply the next time each user's page loads."); qc.invalidateQueries({ queryKey: ["roles"] });
    } catch (e) { setErr(e); }
  }
  return (
    <>
      <div className="topbar"><div><h1>Roles & permissions</h1><div className="muted">Choose what each role can do. Client Admins are always limited to their own client; auditors to their own audits.</div></div>
        {editable && <div className="row"><button className="btn" onClick={() => setAdding(true)}>New role</button>
          <button className="btn primary" disabled={!dirty.length} onClick={save}>Save changes{dirty.length ? ` (${dirty.length})` : ""}</button></div>}</div>
      <ErrorBox error={err} />{msg && <div className="success">{msg}</div>}
      <div className="card table-card"><table>
        <thead><tr><th>Permission</th>{roles.data.map((r: any) => <th key={r.id} style={{ textAlign: "center" }}>{r.name}</th>)}</tr></thead>
        <tbody>{perms.data.map((p: any) => <tr key={p.code}><td>{p.description}<div className="small muted">{p.code}</div></td>
          {roles.data.map((r: any) => <td key={r.id} style={{ textAlign: "center" }}>
            <input type="checkbox" aria-label={`${r.name}: ${p.description}`} checked={cur(r).has(p.code)} disabled={!editable || r.code === "super_admin"} onChange={() => toggle(r, p.code)} /></td>)}</tr>)}</tbody>
      </table></div>
      {adding && <NewRole perms={perms.data} onClose={() => setAdding(false)} onSaved={() => { setAdding(false); qc.invalidateQueries({ queryKey: ["roles"] }); }} />}
    </>
  );
}

function NewRole({ perms, onClose, onSaved }: any) {
  const [name, setName] = useState("");
  const [sel, setSel] = useState<Set<string>>(new Set());
  const [err, setErr] = useState<unknown>(null);
  const code = name.toLowerCase().trim().replace(/[^a-z]+/g, "_").replace(/^_|_$/g, "");
  return (
    <Modal title="New role" onClose={onClose}>
      <ErrorBox error={err} />
      <label className="field">Role name<input value={name} onChange={(e) => setName(e.target.value)} placeholder="e.g. Regional Manager" /></label>
      <div className="small muted" style={{ margin: "6px 0 10px" }}>Code: {code || "—"}</div>
      <div className="grid g2" style={{ gap: 6 }}>{perms.map((p: any) => <label key={p.code} className="row small"><input type="checkbox" checked={sel.has(p.code)} onChange={() => { const s = new Set(sel); s.has(p.code) ? s.delete(p.code) : s.add(p.code); setSel(s); }} />{p.description}</label>)}</div>
      <div className="row" style={{ justifyContent: "flex-end", marginTop: 14 }}><button className="btn primary" disabled={code.length < 3} onClick={async () => {
        try { await api.post("/roles", { code, name, permissions: [...sel] }); onSaved(); } catch (e) { setErr(e); } }}>Create role</button></div>
    </Modal>
  );
}
