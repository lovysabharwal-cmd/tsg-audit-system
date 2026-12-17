import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { MapContainer, Circle, Marker, Popup, TileLayer } from "react-leaflet";
import L from "leaflet";
import { api, auth } from "../lib/api";
import { fmtDateTime, pct } from "../lib/format";
import { ErrorBox, EvidenceAudio, EvidenceImage, Modal, ResultBadge, StatusBadge } from "../components/ui";

const pin = (color: string) => L.divIcon({ className: "", html: `<div style="width:14px;height:14px;border-radius:50%;background:${color};border:2px solid white;box-shadow:0 0 0 1px #0004"></div>`, iconSize: [14, 14], iconAnchor: [7, 7] });

function answerText(q: any, r: any, media: any[] = []): string {
  if (["photo", "multi_photo"].includes(q.type)) return media.filter((m) => m.kind === "photo").length ? `${media.filter((m) => m.kind === "photo").length} photo(s) attached` : "No photo";
  if (q.type === "voice") return media.some((m) => m.kind === "audio") ? "Voice recording attached" : "No recording";
  if (!r) return "Not answered";
  const v = r.value;
  if (v?.na) return "Not applicable";
  const x = v?.v;
  if (x === null || x === undefined) return "—";
  if (["multiple_choice", "dropdown"].includes(q.type)) {
    const opts = Object.fromEntries((q.config.options || []).map((o: any) => [o.value, o.label]));
    return (Array.isArray(x) ? x : [x]).map((y) => opts[y] ?? y).join(", ");
  }
  if (q.type === "yes_no") return x === "yes" ? "Yes" : x === "no" ? "No" : String(x);
  if (q.type === "rating") return `${x} / ${q.config.max ?? 5}`;
  if (q.type === "datetime") return fmtDateTime(x);
  if (q.type === "numeric") return `${x}${q.config.unit ? " " + q.config.unit : ""}`;
  return String(x);
}

export default function AuditDetailPage() {
  const { id } = useParams();
  const qc = useQueryClient();
  const q = useQuery({ queryKey: ["audit", id], queryFn: () => api.get(`/audits/${id}/detail`) });
  const [tab, setTab] = useState("responses");
  const [zoom, setZoom] = useState<string | null>(null);
  const [action, setAction] = useState<null | "approve" | "return" | "reject" | "reopen" | "comment">(null);
  if (q.error) return <ErrorBox error={q.error} />;
  if (!q.data) return <div className="empty">Loading…</div>;
  const d = q.data;
  const a = d.audit;
  const resp = Object.fromEntries(d.responses.map((r: any) => [r.question_id, r]));
  const qscore = Object.fromEntries((d.score?.question_scores || []).map((s: any) => [s.question_id, s]));
  const mediaByQ: Record<string, any[]> = {};
  d.media.forEach((m: any) => (mediaByQ[m.question_id ?? "none"] ||= []).push(m));
  const tx = Object.fromEntries(d.transcriptions.map((t: any) => [t.media_id, t]));
  const notes = Object.fromEntries(d.section_notes.map((n: any) => [n.section_id, n.text]));
  const canReview = auth.can("audits.approve") && ["submitted", "under_review"].includes(a.status);
  const refresh = () => { qc.invalidateQueries({ queryKey: ["audit", id] }); qc.invalidateQueries({ queryKey: ["audits"] }); };

  return (
    <>
      <div className="topbar">
        <div>
          <div className="small"><Link to="/audits">Audits</Link> / {a.audit_code}</div>
          <h1>{a.location_name}</h1>
          <div className="row muted">{a.client_name}{a.brand_name && ` · ${a.brand_name}`} · {a.audit_type} · <StatusBadge status={a.status} />
            {a.has_location_exception && <span className="badge b-warn">Location exception</span>}</div>
        </div>
        <div className="row">
          {auth.can("audits.review") && <button className="btn" onClick={() => setAction("comment")}>Add comment</button>}
          {a.status === "submitted" && auth.can("audits.review") && <button className="btn" onClick={async () => { await api.post(`/audits/${id}/start-review`); refresh(); }}>Start review</button>}
          {canReview && <><button className="btn danger" onClick={() => setAction("reject")}>Reject</button>
            <button className="btn" onClick={() => setAction("return")}>Return for correction</button>
            <button className="btn good" onClick={() => setAction("approve")}>Approve</button></>}
          {auth.can("audits.approve") && ["approved", "rejected"].includes(a.status) && <button className="btn" onClick={() => setAction("reopen")}>Reopen</button>}
        </div>
      </div>

      <div className="grid g3 mb">
        <div className="card">
          <h3>Score</h3>
          {d.score ? <>
            <div className="row"><span className="score-big">{pct(d.score.percentage)}</span><ResultBadge result={d.score.result} /></div>
            <div className="muted small">{d.score.total_score} of {d.score.max_score} weighted points · compliance {pct(d.score.compliance_pct)}</div>
            {d.score.critical_failures.length > 0 && <div className="error small" style={{ marginTop: 10 }}><b>Critical failures:</b> {d.score.critical_failures.map((c: any) => c.code).join(", ")}</div>}
            <div style={{ marginTop: 10 }}>{d.score.section_scores.map((s: any) => (
              <div key={s.section_id} style={{ marginBottom: 8 }}><div className="row small" style={{ justifyContent: "space-between" }}><span>{s.title}</span><b>{pct(s.percentage)}</b></div>
                <div className="bar"><span style={{ width: `${s.percentage ?? 0}%` }} /></div></div>))}</div>
            <div className="small muted">Rule-based score (engine v{d.score.engine_version}). AI does not change it.</div>
          </> : <div className="muted">Scored when the audit is submitted.</div>}
        </div>
        <div className="card">
          <h3>Assignment</h3>
          <dl className="kv">
            <dt>Audit ID</dt><dd>{a.audit_code}</dd>
            <dt>Auditor</dt><dd>{a.auditors.map((x: any) => `${x.full_name}${x.is_lead ? " (lead)" : ""}`).join(", ")}</dd>
            <dt>Scheduled</dt><dd>{a.scheduled_date}</dd>
            <dt>Deadline</dt><dd>{fmtDateTime(a.due_at)}{a.is_overdue && <b style={{ color: "var(--bad)" }}> · overdue</b>}</dd>
            <dt>Started</dt><dd>{fmtDateTime(a.started_at)}</dd>
            <dt>Submitted</dt><dd>{fmtDateTime(a.submitted_at)}</dd>
            <dt>Last sync</dt><dd>{fmtDateTime(a.last_sync_at)}</dd>
            {d.start_device?.model && <><dt>Device</dt><dd>{d.start_device.model} {d.start_device.os ?? ""} {d.start_device.app_version ? `· app ${d.start_device.app_version}` : ""}</dd></>}
          </dl>
        </div>
        <div className="card">
          <h3>Submissions</h3>
          {d.submissions?.length ? d.submissions.map((s: any) => (
            <div key={s.submission_code} className="small" style={{ marginBottom: 8 }}><b>{s.submission_code}</b> · attempt {s.attempt}<br />
              <span className="muted">{fmtDateTime(s.submitted_at)} · {s.summary.answered}/{s.summary.questions} answered · {s.summary.photos} photos · {s.summary.recordings} recordings</span></div>
          )) : <div className="muted">Not submitted yet.</div>}
          {d.instructions && <><h3 style={{ marginTop: 12 }}>Instructions</h3><div className="small">{d.instructions}</div></>}
        </div>
      </div>

      <div className="tabs">
        {[["responses", "Responses & evidence"], ["findings", `Findings (${d.findings.length})`], ["location", "GPS & location"], ["history", "History"]].map(([k, l]) => (
          <button key={k} className={tab === k ? "on" : ""} onClick={() => setTab(k)}>{l}</button>))}
      </div>

      {tab === "responses" && d.template.sections.map((s: any) => (
        <div className="card mb" key={s.id}>
          <h2>{s.title}</h2>
          {s.questions.map((qq: any) => {
            const r = resp[qq.id]; const sc = qscore[qq.id]; const media = mediaByQ[qq.id] || [];
            return (
              <div className="q" key={qq.id}>
                <div className="q-head">
                  <div><span className="muted small">{qq.code}</span> {qq.text} {qq.is_critical && <span className="badge b-bad">Critical</span>}
                    <div className="answer">{answerText(qq, r, media)}</div>
                    {r?.remarks && <div className="small">Auditor remark: {r.remarks}</div>}</div>
                  {sc && sc.max_score > 0 && <div className="right small nowrap"><b>{sc.score} / {sc.max_score}</b>
                    {sc.passed === false && <div style={{ color: "var(--bad)" }}>Failed</div>}{sc.note && <div className="muted">{sc.note}</div>}</div>}
                </div>
                {media.some((m) => m.kind === "photo") && <div className="thumbs">{media.filter((m) => m.kind === "photo").map((m) => (
                  <div key={m.id}><EvidenceImage id={m.id} onOpen={setZoom} />
                    <div className="small muted">{fmtDateTime(m.captured_at)} · {m.source}{m.latitude ? " · GPS ✓" : ""}</div>
                    {m.remarks && <div className="small">{m.remarks}</div>}</div>))}</div>}
                {media.filter((m) => m.kind === "audio").map((m) => (
                  <div key={m.id} style={{ marginTop: 8 }}><EvidenceAudio id={m.id} />
                    {tx[m.id] ? <div className="small" style={{ marginTop: 4 }}><span className="tag-ai">AI transcript</span> {tx[m.id].translated_text ?? tx[m.id].text}</div>
                      : <div className="small muted">Transcription will appear here once AI processing runs.</div>}</div>))}
              </div>);
          })}
          {notes[s.id] && <div className="small" style={{ marginTop: 10 }}><b>Section observation:</b> {notes[s.id]}</div>}
        </div>))}

      {tab === "findings" && <Findings d={d} refresh={refresh} />}
      {tab === "location" && <LocationTab d={d} />}
      {tab === "history" && <div className="card"><ul className="timeline">{d.history?.map((h: any, i: number) => (
        <li key={i}><b>{h.event.replace("_", " ")}</b>{h.to_status && <> → <StatusBadge status={h.to_status} /></>} <span className="muted small">by {h.actor} · {fmtDateTime(h.at)}</span>
          {h.comment && <div className="small">“{h.comment}”</div>}</li>))}</ul></div>}

      {zoom && <Modal title="Evidence" onClose={() => setZoom(null)}><img src={zoom} style={{ width: "100%" }} alt="Evidence full size" /></Modal>}
      {action && <ActionModal id={id!} action={action} onClose={() => setAction(null)} onDone={() => { setAction(null); refresh(); }} />}
    </>
  );
}

function ActionModal({ id, action, onClose, onDone }: { id: string; action: string; onClose: () => void; onDone: () => void }) {
  const [comment, setComment] = useState("");
  const [err, setErr] = useState<unknown>(null);
  const titles: Record<string, string> = { approve: "Approve audit", return: "Return to auditor for correction", reject: "Reject audit", reopen: "Reopen audit", comment: "Add comment" };
  const required = action !== "approve";
  return (
    <Modal title={titles[action]} onClose={onClose}>
      <ErrorBox error={err} />
      <label className="field">{required ? "Comment (required)" : "Comment (optional)"}<textarea rows={4} value={comment} onChange={(e) => setComment(e.target.value)} /></label>
      <div className="row" style={{ justifyContent: "flex-end", marginTop: 12 }}>
        <button className="btn" onClick={onClose}>Cancel</button>
        <button className={`btn ${action === "approve" ? "good" : "primary"}`} disabled={required && !comment.trim()} onClick={async () => {
          try { await api.post(`/audits/${id}/${action}`, { comment: comment || null }); onDone(); } catch (e) { setErr(e); }
        }}>{titles[action]}</button>
      </div>
    </Modal>
  );
}

function Findings({ d, refresh }: { d: any; refresh: () => void }) {
  const editable = auth.can("audits.review") && d.audit.status !== "approved";
  const [adding, setAdding] = useState(false);
  const [f, setF] = useState({ category: "operational", severity: "medium", title: "", description: "", recommendation: "" });
  const qs = Object.fromEntries(d.template.sections.flatMap((s: any) => s.questions.map((q: any) => [q.id, q.code])));
  return (
    <div className="card">
      <div className="row" style={{ justifyContent: "space-between" }}><h2>Findings</h2>{editable && <button className="btn sm" onClick={() => setAdding(true)}>Add reviewer finding</button>}</div>
      <p className="small muted">Findings marked <span className="tag-ai">AI</span> were generated automatically and stay labelled as AI even after editing. The auditor's original responses are never changed.</p>
      {!d.findings.length && <div className="empty">No findings yet. AI findings are produced after submission (Phase 3).</div>}
      {d.findings.map((x: any) => (
        <div className="q" key={x.id} style={{ opacity: x.status === "dismissed" ? 0.5 : 1 }}>
          <div className="q-head"><div>{x.is_ai && <span className="tag-ai">AI</span>} <b>{x.title}</b> <span className={`badge ${x.severity === "critical" || x.severity === "high" ? "b-bad" : x.severity === "medium" ? "b-warn" : "b-neutral"}`}>{x.severity}</span>
            <span className="small muted"> · {x.category}{x.question_id && ` · ${qs[x.question_id]}`} · {x.status}</span>
            <div className="small">{x.description}</div>{x.recommendation && <div className="small"><b>Recommendation:</b> {x.recommendation}</div>}</div>
            {editable && x.is_ai && <div className="row">{x.status !== "accepted" && <button className="btn sm" onClick={async () => { await api.patch(`/audits/${d.audit.id}/findings/${x.id}`, { status: "accepted" }); refresh(); }}>Accept</button>}
              {x.status !== "dismissed" && <button className="btn sm danger" onClick={async () => { await api.patch(`/audits/${d.audit.id}/findings/${x.id}`, { status: "dismissed" }); refresh(); }}>Dismiss</button>}</div>}</div>
        </div>))}
      {adding && <Modal title="Add reviewer finding" onClose={() => setAdding(false)}>
        <div className="form-grid">
          <label className="field">Category<select value={f.category} onChange={(e) => setF({ ...f, category: e.target.value })}>{["cleanliness", "merchandising", "compliance", "service", "operational", "complaint", "positive", "other"].map((c) => <option key={c}>{c}</option>)}</select></label>
          <label className="field">Severity<select value={f.severity} onChange={(e) => setF({ ...f, severity: e.target.value })}>{["low", "medium", "high", "critical"].map((c) => <option key={c}>{c}</option>)}</select></label>
          <label className="field full">Title<input value={f.title} onChange={(e) => setF({ ...f, title: e.target.value })} /></label>
          <label className="field full">Description<textarea rows={3} value={f.description} onChange={(e) => setF({ ...f, description: e.target.value })} /></label>
          <label className="field full">Recommendation<textarea rows={2} value={f.recommendation} onChange={(e) => setF({ ...f, recommendation: e.target.value })} /></label>
          <div className="full row" style={{ justifyContent: "flex-end" }}><button className="btn primary" disabled={!f.title || !f.description} onClick={async () => {
            await api.post(`/audits/${d.audit.id}/findings`, { ...f, is_positive: f.category === "positive" }); setAdding(false); refresh(); }}>Save finding</button></div>
        </div></Modal>}
    </div>
  );
}

function LocationTab({ d }: { d: any }) {
  const ev = d.location_events || [];
  const loc = d.media.length || ev.length ? ev.find((e: any) => e.latitude) : null;
  const center: [number, number] = loc ? [loc.latitude, loc.longitude] : [20.59, 78.96];
  const colors: Record<string, string> = { start: "#257de0", submit: "#0e7a2f", evidence: "#f2a600" };
  return (
    <div className="grid g2">
      <div className="map">
        <MapContainer center={center} zoom={loc ? 15 : 5} style={{ height: "100%" }}>
          <TileLayer url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png" attribution="© OpenStreetMap" />
          {ev.filter((e: any) => e.latitude).map((e: any, i: number) => (
            <Marker key={i} position={[e.latitude, e.longitude]} icon={pin(colors[e.event] || "#666")}><Popup>{e.event} · {fmtDateTime(e.recorded_at)}<br />±{e.accuracy_m ?? "?"} m</Popup></Marker>))}
          {loc && ev[0]?.distance_m != null && <Circle center={center} radius={8} />}
        </MapContainer>
      </div>
      <div className="card table-card"><table>
        <thead><tr><th>Event</th><th>Time</th><th>Accuracy</th><th>Distance to store</th><th>Geofence</th></tr></thead>
        <tbody>{ev.map((e: any, i: number) => <tr key={i}><td><span style={{ color: colors[e.event] }}>●</span> {e.event}</td><td className="small">{fmtDateTime(e.recorded_at)}</td><td className="small">{e.accuracy_m != null ? `±${e.accuracy_m} m` : "—"}</td>
          <td className="small">{e.distance_m != null ? `${Math.round(e.distance_m)} m` : "—"}</td>
          <td>{e.within_geofence === true ? <span className="badge b-good">Inside</span> : e.within_geofence === false ? <span className="badge b-bad" title={e.exception_reason}>Outside</span> : <span className="muted">—</span>}
            {e.exception_reason && <div className="small muted">{e.exception_reason}</div>}</td></tr>)}</tbody>
      </table></div>
    </div>
  );
}
