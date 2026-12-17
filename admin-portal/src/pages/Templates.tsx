import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, auth } from "../lib/api";
import { fmtDate } from "../lib/format";
import { ErrorBox } from "../components/ui";

const TYPE_LABEL: Record<string, string> = { multiple_choice: "Multiple choice", yes_no: "Yes / No", rating: "Rating", numeric: "Numeric", text: "Text",
  dropdown: "Dropdown", datetime: "Date & time", photo: "Photo", voice: "Voice recording", multi_photo: "Multiple photos", observation: "Observation" };

export default function TemplatesPage() {
  const q = useQuery({ queryKey: ["templates"], queryFn: () => api.get("/templates") });
  const clients = useQuery({ queryKey: ["clients"], queryFn: () => api.get("/clients") });
  const cname = Object.fromEntries((clients.data || []).map((c: any) => [c.id, c.name]));
  return (
    <>
      <div className="topbar"><div><h1>Audit templates</h1><div className="muted">Questionnaires, scoring rules and evidence requirements. Published versions are locked; edits create a new version.</div></div>
        {auth.can("templates.manage") && <Link className="btn primary" to="/templates/new">New template</Link>}</div>
      <ErrorBox error={q.error} />
      <div className="card table-card"><table>
        <thead><tr><th>Template</th><th>Type</th><th>Client</th><th>Version</th><th className="right">Questions</th><th>Status</th><th>Updated</th></tr></thead>
        <tbody>{q.data?.map((t: any) => <tr key={t.id}><td><Link to={`/templates/${t.id}`}><b>{t.name}</b></Link><div className="small muted">{t.code}</div></td><td className="small">{t.audit_type}</td>
          <td className="small">{t.client_id ? cname[t.client_id] : "All clients"}</td><td>v{t.version}</td><td className="right">{t.question_count}</td>
          <td><span className={`badge ${t.status === "published" ? "b-good" : t.status === "draft" ? "b-warn" : "b-neutral"}`}>{t.status}</span></td><td className="small">{fmtDate(t.updated_at)}</td></tr>)}</tbody>
      </table></div>
    </>
  );
}

export function TemplateView() {
  const { id } = useParams();
  const nav = useNavigate();
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["template", id], queryFn: () => api.get(`/templates/${id}`) });
  const [err, setErr] = useState<unknown>(null);
  if (!q.data) return <ErrorBox error={q.error} />;
  const t = q.data;
  const s = t.settings;
  const act = async (path: string) => {
    try { const r = await api.post(`/templates/${id}/${path}`); qc.invalidateQueries({ queryKey: ["templates"] }); nav(`/templates/${r.id}`); qc.invalidateQueries({ queryKey: ["template", r.id] }); }
    catch (e) { setErr(e); }
  };
  return (
    <>
      <div className="topbar"><div><div className="small"><Link to="/templates">Templates</Link> / {t.code}</div><h1>{t.name} <span className="muted">v{t.version}</span> <span className={`badge ${t.status === "published" ? "b-good" : t.status === "draft" ? "b-warn" : "b-neutral"}`}>{t.status}</span></h1><div className="muted">{t.description}</div></div>
        {auth.can("templates.manage") && <div className="row">
          {t.status === "draft" && <Link className="btn" to={`/templates/${id}/edit`}>Edit</Link>}
          {t.status === "draft" && <button className="btn primary" onClick={() => act("publish")}>Publish</button>}
          <button className="btn" onClick={async () => { const code = prompt("Code for the copy (e.g. RETAIL-STD-ZOOM)"); if (!code) return;
            try { const r = await api.post(`/templates/${id}/duplicate?new_code=${encodeURIComponent(code)}`); nav(`/templates/${r.id}/edit`); } catch (e) { setErr(e); } }}>Duplicate</button>
          {t.status !== "draft" && <button className="btn" onClick={() => act("new-version")}>Create new version</button>}</div>}</div>
      <ErrorBox error={err} />
      <div className="card mb"><dl className="kv">
        <dt>Geofence</dt><dd>{s.geofence_enabled ? `${s.geofence_radius_m} m radius${s.geofence_block_start ? ", start blocked outside" : ", warning only"}` : "Off"}</dd>
        <dt>Photos</dt><dd>{s.camera_only || s.allow_gallery === false ? "Camera only (gallery blocked)" : "Camera or gallery"}</dd>
        <dt>Pass mark</dt><dd>{s.pass_threshold_pct}%{s.critical_failure_fails_audit ? ", any critical failure fails the audit" : ""}</dd>
        <dt>Expected duration</dt><dd>{s.expected_duration_min} minutes</dd>
        <dt>Instructions</dt><dd>{t.instructions || "—"}</dd>
      </dl></div>
      {t.sections.map((sec: any) => <div className="card mb" key={sec.id}><h2>{sec.title} <span className="muted small">weight {sec.weight}</span></h2>
        <table><thead><tr><th>Code</th><th>Question</th><th>Type</th><th className="right">Max</th><th className="right">Weight</th><th>Rules</th><th>Evidence</th></tr></thead><tbody>
          {sec.questions.map((q: any) => <tr key={q.id}><td className="small">{q.code}</td><td>{q.text}{q.is_critical && <> <span className="badge b-bad">Critical</span></>}{!q.is_mandatory && <span className="small muted"> (optional)</span>}</td>
            <td className="small">{TYPE_LABEL[q.type]}</td><td className="right">{q.max_score || "—"}</td><td className="right">{q.weight}</td>
            <td className="small">{Object.keys(q.pass_condition).length ? `Pass if ${JSON.stringify(q.pass_condition)}` : ""}{q.negative_marks ? ` · −${q.negative_marks} on fail` : ""}{q.allow_na ? " · N/A allowed" : ""}</td>
            <td className="small">{[q.evidence.photo_required && `${q.evidence.min_photos ?? 1}+ photo`, q.evidence.photo_on_fail && "photo if failed", q.evidence.voice_required && "voice", q.evidence.remarks_required && "remarks"].filter(Boolean).join(", ")}</td></tr>)}
        </tbody></table></div>)}
    </>
  );
}
