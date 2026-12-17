import { useQuery, useQueryClient } from "@tanstack/react-query";
import { FormEvent, useState } from "react";
import { api, auth } from "../lib/api";
import { ErrorBox, Modal, Pager } from "../components/ui";

const EMPTY = { client_id: "", brand_id: "", region_id: "", code: "", name: "", location_type: "store", address: "", city: "", state: "", pincode: "", latitude: "", longitude: "", geofence_radius_m: "", contact_name: "", contact_phone: "", is_active: true };

export default function LocationsPage() {
  const qc = useQueryClient();
  const [f, setF] = useState({ client_id: "", region_id: "", q: "" });
  const [page, setPage] = useState(1);
  const [edit, setEdit] = useState<any | null>(null);
  const clients = useQuery({ queryKey: ["clients"], queryFn: () => api.get("/clients") });
  const regions = useQuery({ queryKey: ["regions"], queryFn: () => api.get("/regions") });
  const q = useQuery({ queryKey: ["locations", f, page], queryFn: () => api.get("/locations", { ...f, page, page_size: 50 }) });
  return (
    <>
      <div className="topbar"><div><h1>Stores & dealers</h1><div className="muted">Audit locations with GPS coordinates for geofencing</div></div>
        {auth.can("clients.manage") && <button className="btn primary" onClick={() => setEdit(EMPTY)}>Add location</button>}</div>
      <div className="filters">
        <input placeholder="Search name, code or city" value={f.q} onChange={(e) => { setF({ ...f, q: e.target.value }); setPage(1); }} />
        <select value={f.client_id} onChange={(e) => setF({ ...f, client_id: e.target.value })}><option value="">All clients</option>{clients.data?.map((c: any) => <option key={c.id} value={c.id}>{c.name}</option>)}</select>
        <select value={f.region_id} onChange={(e) => setF({ ...f, region_id: e.target.value })}><option value="">All regions</option>{regions.data?.map((r: any) => <option key={r.id} value={r.id}>{r.name}</option>)}</select>
      </div>
      <ErrorBox error={q.error} />
      <div className="card table-card"><table>
        <thead><tr><th>Location</th><th>Client / brand</th><th>Type</th><th>City</th><th>Region</th><th>GPS</th><th>Geofence</th><th></th></tr></thead>
        <tbody>{q.data?.items.map((l: any) => <tr key={l.id}><td><b>{l.name}</b><div className="small muted">{l.code}</div></td><td className="small">{l.client_name}<div className="muted">{l.brand_name}</div></td>
          <td className="small">{l.location_type}</td><td className="small">{l.city}, {l.state}</td><td className="small">{l.region_name}</td>
          <td className="small">{l.latitude != null ? `${l.latitude.toFixed(4)}, ${l.longitude.toFixed(4)}` : <span style={{ color: "var(--warn)" }}>Missing</span>}</td>
          <td className="small">{l.geofence_radius_m ? `${l.geofence_radius_m} m` : "Template default"}</td>
          <td>{auth.can("clients.manage") && <button className="btn sm" onClick={() => setEdit(l)}>Edit</button>}</td></tr>)}</tbody></table>
        {q.data && <Pager page={page} pageSize={50} total={q.data.total} onPage={setPage} />}</div>
      {edit && <LocationModal loc={edit} clients={clients.data || []} regions={regions.data || []} onClose={() => setEdit(null)} onSaved={() => { setEdit(null); qc.invalidateQueries({ queryKey: ["locations"] }); }} />}
    </>
  );
}

function LocationModal({ loc, clients, regions, onClose, onSaved }: any) {
  const [f, setF] = useState<any>(Object.fromEntries(Object.entries({ ...EMPTY, ...loc }).map(([k, v]) => [k, v ?? ""])));
  const [err, setErr] = useState<unknown>(null);
  const set = (k: string, v: unknown) => setF({ ...f, [k]: v });
  const brands = clients.find((c: any) => c.id === f.client_id)?.brands || [];
  async function save(e: FormEvent) {
    e.preventDefault();
    const n = (v: string) => (v === "" ? null : Number(v));
    const body = { ...Object.fromEntries(Object.keys(EMPTY).map((k) => [k, f[k] === "" ? null : f[k]])), latitude: n(f.latitude), longitude: n(f.longitude), geofence_radius_m: n(f.geofence_radius_m), is_active: !!f.is_active };
    try { loc.id ? await api.put(`/locations/${loc.id}`, body) : await api.post("/locations", body); onSaved(); } catch (x) { setErr(x); }
  }
  return (
    <Modal title={loc.id ? `Edit ${loc.name}` : "Add location"} onClose={onClose}>
      <ErrorBox error={err} />
      <form className="form-grid" onSubmit={save}>
        <label className="field">Client<select required value={f.client_id} onChange={(e) => set("client_id", e.target.value)}><option value="">Choose…</option>{clients.map((c: any) => <option key={c.id} value={c.id}>{c.name}</option>)}</select></label>
        <label className="field">Brand<select value={f.brand_id} onChange={(e) => set("brand_id", e.target.value)}><option value="">—</option>{brands.map((b: any) => <option key={b.id} value={b.id}>{b.name}</option>)}</select></label>
        <label className="field">Code<input required value={f.code} onChange={(e) => set("code", e.target.value)} /></label>
        <label className="field">Name<input required value={f.name} onChange={(e) => set("name", e.target.value)} /></label>
        <label className="field">Type<select value={f.location_type} onChange={(e) => set("location_type", e.target.value)}>{["store", "dealer", "branch", "warehouse", "other"].map((t) => <option key={t}>{t}</option>)}</select></label>
        <label className="field">Region<select value={f.region_id} onChange={(e) => set("region_id", e.target.value)}><option value="">—</option>{regions.map((r: any) => <option key={r.id} value={r.id}>{r.name}</option>)}</select></label>
        <label className="field full">Address<input value={f.address} onChange={(e) => set("address", e.target.value)} /></label>
        <label className="field">City<input value={f.city} onChange={(e) => set("city", e.target.value)} /></label>
        <label className="field">State<input value={f.state} onChange={(e) => set("state", e.target.value)} /></label>
        <label className="field">Latitude<input inputMode="decimal" value={f.latitude} onChange={(e) => set("latitude", e.target.value)} /></label>
        <label className="field">Longitude<input inputMode="decimal" value={f.longitude} onChange={(e) => set("longitude", e.target.value)} /></label>
        <label className="field">Geofence radius (m)<input inputMode="numeric" placeholder="Template default" value={f.geofence_radius_m} onChange={(e) => set("geofence_radius_m", e.target.value)} /></label>
        <label className="field">PIN code<input value={f.pincode} onChange={(e) => set("pincode", e.target.value)} /></label>
        <div className="full row" style={{ justifyContent: "flex-end" }}><button type="button" className="btn" onClick={onClose}>Cancel</button><button className="btn primary">Save</button></div>
      </form>
    </Modal>
  );
}
