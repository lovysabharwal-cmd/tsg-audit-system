import { useQuery, useQueryClient } from "@tanstack/react-query";
import { FormEvent, useState } from "react";
import { api, auth } from "../lib/api";
import { ErrorBox, Modal } from "../components/ui";

export default function ClientsPage() {
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["clients"], queryFn: () => api.get("/clients") });
  const [edit, setEdit] = useState<any | null>(null);
  const [brandFor, setBrandFor] = useState<any | null>(null);
  return (
    <>
      <div className="topbar"><div><h1>Clients & brands</h1><div className="muted">Corporate clients, their brands, report branding and audit requirements</div></div>
        {auth.can("clients.manage") && <button className="btn primary" onClick={() => setEdit({ code: "", name: "", industry: "", contact_name: "", contact_email: "", contact_phone: "", is_active: true, branding: { primary_color: "#0b3d91", show_tsg_branding: true }, requirements: {} })}>Add client</button>}</div>
      <ErrorBox error={q.error} />
      <div className="grid g2">{q.data?.map((c: any) => (
        <div className="card" key={c.id}>
          <div className="row" style={{ justifyContent: "space-between" }}>
            <div className="row"><span style={{ width: 14, height: 14, borderRadius: 4, background: c.branding?.primary_color || "#ccc" }} /><h2 style={{ margin: 0 }}>{c.name}</h2>{!c.is_active && <span className="badge b-neutral">Inactive</span>}</div>
            {auth.can("clients.manage") && <button className="btn sm" onClick={() => setEdit(c)}>Edit</button>}</div>
          <div className="small muted" style={{ margin: "6px 0 10px" }}>{c.code} · {c.industry || "—"} · {c.contact_name || "No contact"} {c.contact_email && `· ${c.contact_email}`}</div>
          <div className="row">{c.brands.map((b: any) => <span key={b.id} className="badge b-info">{b.name}</span>)}
            {auth.can("clients.manage") && <button className="btn sm" onClick={() => setBrandFor(c)}>+ Brand</button>}</div>
          {c.requirements?.camera_only && <div className="small" style={{ marginTop: 8 }}>Requirement: camera-only evidence</div>}
        </div>))}</div>
      {edit && <ClientModal client={edit} onClose={() => setEdit(null)} onSaved={() => { setEdit(null); qc.invalidateQueries({ queryKey: ["clients"] }); }} />}
      {brandFor && <BrandModal client={brandFor} onClose={() => setBrandFor(null)} onSaved={() => { setBrandFor(null); qc.invalidateQueries({ queryKey: ["clients"] }); }} />}
    </>
  );
}

function ClientModal({ client, onClose, onSaved }: any) {
  const [f, setF] = useState({ ...client });
  const [err, setErr] = useState<unknown>(null);
  const set = (k: string, v: unknown) => setF({ ...f, [k]: v });
  async function save(e: FormEvent) {
    e.preventDefault();
    const body = { code: f.code, name: f.name, industry: f.industry || null, contact_name: f.contact_name || null, contact_email: f.contact_email || null,
      contact_phone: f.contact_phone || null, is_active: f.is_active, branding: f.branding, requirements: f.requirements };
    try { client.id ? await api.put(`/clients/${client.id}`, body) : await api.post("/clients", body); onSaved(); } catch (x) { setErr(x); }
  }
  return (
    <Modal title={client.id ? `Edit ${client.name}` : "Add client"} onClose={onClose}>
      <ErrorBox error={err} />
      <form className="form-grid" onSubmit={save}>
        <label className="field">Client code<input required value={f.code} onChange={(e) => set("code", e.target.value.toUpperCase())} /></label>
        <label className="field">Name<input required value={f.name} onChange={(e) => set("name", e.target.value)} /></label>
        <label className="field">Industry<input value={f.industry || ""} onChange={(e) => set("industry", e.target.value)} /></label>
        <label className="field">Contact person<input value={f.contact_name || ""} onChange={(e) => set("contact_name", e.target.value)} /></label>
        <label className="field">Contact email<input type="email" value={f.contact_email || ""} onChange={(e) => set("contact_email", e.target.value)} /></label>
        <label className="field">Contact phone<input value={f.contact_phone || ""} onChange={(e) => set("contact_phone", e.target.value)} /></label>
        <label className="field">Report colour<input type="color" value={f.branding?.primary_color || "#0b3d91"} onChange={(e) => set("branding", { ...f.branding, primary_color: e.target.value })} /></label>
        <label className="field">Options
          <span className="row" style={{ fontWeight: 400, color: "var(--text)" }}><input type="checkbox" checked={!!f.requirements?.camera_only} onChange={(e) => set("requirements", { ...f.requirements, camera_only: e.target.checked })} /> Camera-only evidence</span>
          <span className="row" style={{ fontWeight: 400, color: "var(--text)" }}><input type="checkbox" checked={f.branding?.show_tsg_branding !== false} onChange={(e) => set("branding", { ...f.branding, show_tsg_branding: e.target.checked })} /> TSG branding on reports</span>
          <span className="row" style={{ fontWeight: 400, color: "var(--text)" }}><input type="checkbox" checked={f.is_active} onChange={(e) => set("is_active", e.target.checked)} /> Active</span></label>
        <div className="full row" style={{ justifyContent: "flex-end" }}><button type="button" className="btn" onClick={onClose}>Cancel</button><button className="btn primary">Save</button></div>
      </form>
    </Modal>
  );
}

function BrandModal({ client, onClose, onSaved }: any) {
  const [name, setName] = useState("");
  const [err, setErr] = useState<unknown>(null);
  return (
    <Modal title={`Add brand to ${client.name}`} onClose={onClose}>
      <ErrorBox error={err} />
      <label className="field">Brand name<input value={name} onChange={(e) => setName(e.target.value)} autoFocus /></label>
      <div className="row" style={{ justifyContent: "flex-end", marginTop: 12 }}><button className="btn primary" disabled={!name} onClick={async () => {
        try { await api.post(`/clients/${client.id}/brands`, { name }); onSaved(); } catch (x) { setErr(x); } }}>Add brand</button></div>
    </Modal>
  );
}
