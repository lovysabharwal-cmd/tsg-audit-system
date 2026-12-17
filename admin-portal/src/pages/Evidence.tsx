import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";
import { api } from "../lib/api";
import { fmtDateTime } from "../lib/format";
import { ErrorBox, EvidenceAudio, Modal, Pager, useMediaUrl } from "../components/ui";

function Tile({ m, onOpen }: { m: any; onOpen: (m: any, url: string) => void }) {
  const url = useMediaUrl(m.kind === "photo" ? m.id : null);
  return (
    <div className="card" style={{ padding: 0, overflow: "hidden" }}>
      {m.kind === "photo"
        ? <div style={{ aspectRatio: "4/3", background: "#e6eaf2", cursor: "zoom-in" }} onClick={() => url && onOpen(m, url)}>
            {url && <img src={url} alt={m.remarks || m.question_text || "Evidence"} style={{ width: "100%", height: "100%", objectFit: "cover" }} />}</div>
        : <div style={{ padding: 12, background: "#f4f6fa" }}><div className="small muted">🎙 Voice · {m.duration_sec ? `${Math.round(m.duration_sec)} s` : ""} · {m.language === "hi" ? "Hindi" : "English"}</div><EvidenceAudio id={m.id} /></div>}
      <div style={{ padding: 10 }} className="small">
        <div><Link to={`/audits/${m.audit_id}`}><b>{m.audit_code}</b></Link> · {m.question_code ?? "General"}</div>
        <div className="muted">{m.location_name} · {m.client_name}</div>
        <div className="muted">{fmtDateTime(m.captured_at)} · {m.auditor}</div>
        <div className="row" style={{ gap: 6, marginTop: 4 }}>
          <span className={`badge ${m.source === "gallery" ? "b-warn" : "b-neutral"}`}>{m.source}</span>
          {m.latitude != null ? <span className="badge b-good">GPS</span> : <span className="badge b-bad">No GPS</span>}
        </div>
        {m.remarks && <div style={{ marginTop: 4 }}>“{m.remarks}”</div>}
      </div>
    </div>
  );
}

export default function EvidencePage() {
  const [f, setF] = useState({ kind: "", client_id: "", auditor_id: "", question_code: "", source: "", date_from: "", date_to: "" });
  const [page, setPage] = useState(1);
  const [zoom, setZoom] = useState<{ m: any; url: string } | null>(null);
  const clients = useQuery({ queryKey: ["clients"], queryFn: () => api.get("/clients") });
  const auditors = useQuery({ queryKey: ["auditors"], queryFn: () => api.get("/users", { role: "auditor", page_size: 200 }) });
  const q = useQuery({ queryKey: ["evidence", f, page], queryFn: () => api.get("/evidence", { ...f, page, page_size: 48 }) });
  const set = (k: string, v: string) => { setF({ ...f, [k]: v }); setPage(1); };
  return (
    <>
      <div className="topbar"><div><h1>Evidence library</h1><div className="muted">Every photo and voice recording, with its capture time, GPS and source. Files are stored exactly as uploaded.</div></div></div>
      <div className="filters">
        <select value={f.kind} onChange={(e) => set("kind", e.target.value)}><option value="">Photos and recordings</option><option value="photo">Photos</option><option value="audio">Recordings</option></select>
        <select value={f.client_id} onChange={(e) => set("client_id", e.target.value)}><option value="">All clients</option>{clients.data?.map((c: any) => <option key={c.id} value={c.id}>{c.name}</option>)}</select>
        <select value={f.auditor_id} onChange={(e) => set("auditor_id", e.target.value)}><option value="">All auditors</option>{auditors.data?.items?.map((u: any) => <option key={u.id} value={u.id}>{u.full_name}</option>)}</select>
        <select value={f.source} onChange={(e) => set("source", e.target.value)}><option value="">Any source</option><option value="camera">Camera</option><option value="gallery">Gallery</option><option value="recorder">Recorder</option></select>
        <input placeholder="Question code" value={f.question_code} onChange={(e) => set("question_code", e.target.value.toUpperCase())} style={{ width: 130 }} />
        <label className="row small">From <input type="date" value={f.date_from} onChange={(e) => set("date_from", e.target.value)} /></label>
        <label className="row small">To <input type="date" value={f.date_to} onChange={(e) => set("date_to", e.target.value)} /></label>
      </div>
      <ErrorBox error={q.error} />
      <div className="grid" style={{ gridTemplateColumns: "repeat(auto-fill, minmax(220px, 1fr))" }}>
        {q.data?.items.map((m: any) => <Tile key={m.id} m={m} onOpen={(m, url) => setZoom({ m, url })} />)}
      </div>
      {q.data && !q.data.items.length && <div className="empty">No evidence matches these filters</div>}
      {q.data && <div className="card table-card" style={{ marginTop: 16 }}><Pager page={page} pageSize={48} total={q.data.total} onPage={setPage} /></div>}
      {zoom && <Modal title={`${zoom.m.audit_code} · ${zoom.m.question_code ?? "General"}`} onClose={() => setZoom(null)}>
        <img src={zoom.url} style={{ width: "100%", borderRadius: 8 }} alt="Evidence full size" />
        <dl className="kv" style={{ marginTop: 12 }}>
          <dt>Question</dt><dd>{zoom.m.question_text ?? "—"}</dd>
          <dt>Captured</dt><dd>{fmtDateTime(zoom.m.captured_at)} by {zoom.m.auditor}</dd>
          <dt>Uploaded</dt><dd>{fmtDateTime(zoom.m.uploaded_at)}</dd>
          <dt>GPS</dt><dd>{zoom.m.latitude != null ? `${zoom.m.latitude.toFixed(5)}, ${zoom.m.longitude.toFixed(5)} (±${zoom.m.gps_accuracy_m ?? "?"} m)` : "Not captured"}</dd>
          <dt>Source</dt><dd>{zoom.m.source}</dd>
          {zoom.m.exif && <><dt>Image</dt><dd>{zoom.m.exif.width}×{zoom.m.exif.height}{zoom.m.exif.model ? ` · ${zoom.m.exif.make ?? ""} ${zoom.m.exif.model}` : ""}{zoom.m.exif.datetime ? ` · EXIF time ${zoom.m.exif.datetime}` : ""}</dd></>}
          <dt>SHA-256</dt><dd className="small" style={{ wordBreak: "break-all" }}>{zoom.m.sha256}</dd>
        </dl>
      </Modal>}
    </>
  );
}
