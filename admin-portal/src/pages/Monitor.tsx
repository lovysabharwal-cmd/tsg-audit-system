import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { MapContainer, Marker, Popup, TileLayer } from "react-leaflet";
import L from "leaflet";
import { api } from "../lib/api";
import { fmtDateTime } from "../lib/format";
import { ErrorBox, StatusBadge } from "../components/ui";

const COLORS: Record<string, string> = { assigned: "#8a94a6", in_progress: "#257de0", returned: "#b42318", submitted: "#f2a600" };
const icon = (c: string) => L.divIcon({ className: "", html: `<div style="width:16px;height:16px;border-radius:50%;background:${c};border:2px solid white;box-shadow:0 0 0 1px #0005"></div>`, iconSize: [16, 16], iconAnchor: [8, 8] });

export default function MonitorPage() {
  const q = useQuery({ queryKey: ["monitor"], queryFn: () => api.get("/audits/monitor/live"), refetchInterval: 30_000 });
  const rows: any[] = q.data || [];
  return (
    <>
      <div className="topbar"><div><h1>Live monitoring</h1><div className="muted">Open and just-submitted audits · refreshes every 30 seconds</div></div>
        <div className="row small">{Object.entries(COLORS).map(([k, c]) => <span key={k} className="row" style={{ gap: 4 }}><span style={{ color: c }}>●</span>{k.replace("_", " ")}</span>)}</div></div>
      <ErrorBox error={q.error} />
      <div className="map mb">
        <MapContainer center={[21, 78]} zoom={5} style={{ height: "100%" }}>
          <TileLayer url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" attribution="© OpenStreetMap" />
          {rows.filter((r) => r.location_lat).map((r) => {
            const p = r.start_gps?.lat ? [r.start_gps.lat, r.start_gps.lng] : [r.location_lat, r.location_lng];
            return <Marker key={r.id} position={p as [number, number]} icon={icon(COLORS[r.status] || "#666")}>
              <Popup><b>{r.audit_code}</b><br />{r.location_name}<br />{r.auditors.map((a: any) => a.full_name).join(", ")}<br />{r.status}<br /><Link to={`/audits/${r.id}`}>Open</Link></Popup></Marker>;
          })}
        </MapContainer>
      </div>
      <div className="card table-card"><table>
        <thead><tr><th>Audit</th><th>Auditor</th><th>Status</th><th>Started</th><th>Start GPS</th><th>Last sync</th><th className="right">Evidence</th><th>Submit GPS</th></tr></thead>
        <tbody>{rows.map((r) => <tr key={r.id}>
          <td><Link to={`/audits/${r.id}`}><b>{r.audit_code}</b></Link><div className="small muted">{r.location_name}</div></td>
          <td className="small">{r.auditors.map((a: any) => a.full_name).join(", ")}</td>
          <td><StatusBadge status={r.status} />{r.is_overdue && <div className="small" style={{ color: "var(--bad)" }}>Overdue</div>}</td>
          <td className="small">{fmtDateTime(r.started_at)}</td>
          <td className="small">{r.start_gps ? <>{r.start_gps.distance_m != null ? `${Math.round(r.start_gps.distance_m)} m away` : "captured"} {r.start_gps.within_geofence === false && <span className="badge b-bad">Outside</span>}</> : "—"}</td>
          <td className="small">{fmtDateTime(r.last_sync_at)}</td>
          <td className="right">{r.evidence_uploaded}</td>
          <td className="small">{r.submit_gps ? (r.submit_gps.within_geofence === false ? <span className="badge b-bad">Outside</span> : "OK") : "—"}</td>
        </tr>)}</tbody></table>
        {!rows.length && <div className="empty">No active audits</div>}</div>
    </>
  );
}
