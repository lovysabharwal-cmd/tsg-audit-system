import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Download, FileText } from "lucide-react";
import { api, auth, download } from "../lib/api";
import { fmtDate, pct } from "../lib/format";
import { ErrorBox, Pager, ResultBadge } from "../components/ui";
import { NotYetActive, PageHead, Skeleton, useToast } from "../components/system";
import { ScoreBars, ScoreTrend, VolumeChart } from "../components/charts";

export default function ReportsPage() {
  const nav = useNavigate();
  const toast = useToast();
  const [weeks, setWeeks] = useState(12);
  const [clientId, setClientId] = useState("");
  const [page, setPage] = useState(1);
  const canAnalytics = auth.can("audits.view_all");
  const clients = useQuery({ queryKey: ["clients"], queryFn: () => api.get("/clients") });
  const s = useQuery({ queryKey: ["dashboard"], queryFn: () => api.get("/dashboard/summary"), enabled: canAnalytics });
  const t = useQuery({ queryKey: ["trends", weeks], queryFn: () => api.get("/dashboard/trends", { weeks }), enabled: canAnalytics });
  const approved = useQuery({ queryKey: ["audits", "approved", clientId, page], queryFn: () => api.get("/audits", { status: "approved", client_id: clientId, page, page_size: 15 }) });
  return (
    <>
      <PageHead title="Reports & analytics" sub="Performance trends and approved audit reports">
        <select value={clientId} onChange={(e) => { setClientId(e.target.value); setPage(1); }}><option value="">All clients</option>
          {clients.data?.map((c: any) => <option key={c.id} value={c.id}>{c.name}</option>)}</select>
        {auth.can("data.export") && <button className="btn" onClick={() => download("/exports/audits", { client_id: clientId, status: "approved" }, `tsg-approved-audits-${new Date().toISOString().slice(0, 10)}.xlsx`)
          .then(() => toast("success", "Excel export downloaded")).catch((e) => toast("error", e.message))}><Download size={16} />Export to Excel</button>}
      </PageHead>
      <ErrorBox error={s.error || approved.error} />
      {canAnalytics && <>
        <div className="row mb">
          <div className="seg" role="tablist">{[4, 12, 26, 52].map((w) => <button key={w} className={weeks === w ? "on" : ""} onClick={() => setWeeks(w)}>{w === 52 ? "1 year" : `${w} weeks`}</button>)}</div>
        </div>
        <div className="grid g2 mb">
          <div className="card"><div className="card-head"><h2>Audit volume</h2></div>{t.data ? <VolumeChart data={t.data} /> : <Skeleton h={240} />}</div>
          <div className="card"><div className="card-head"><h2>Average score trend</h2></div>{t.data ? <ScoreTrend data={t.data} /> : <Skeleton h={240} />}</div>
        </div>
        <div className="grid g2 mb">
          <div className="card"><div className="card-head"><h2>Client performance</h2><span className="small muted">avg score, approved audits</span></div>{s.data ? <ScoreBars data={s.data.client_performance} nameKey="client" /> : <Skeleton h={150} />}</div>
          <div className="card"><div className="card-head"><h2>Auditor performance</h2><span className="small muted">avg score, approved audits</span></div>{s.data ? <ScoreBars data={s.data.auditor_performance} nameKey="auditor" /> : <Skeleton h={150} />}</div>
        </div>
      </>}
      <div className="mb"><NotYetActive><b>Branded PDF reports arrive in Phase 3</b>, after TSG shares its logo and sample report layout. Until then, open an approved audit for its full scored report, or export to Excel.</NotYetActive></div>
      <div className="card table-card">
        <div className="card-head" style={{ padding: "16px 16px 0" }}><h2><FileText size={18} style={{ verticalAlign: -3 }} /> Approved audit reports</h2></div>
        <table><thead><tr><th>Audit ID</th><th>Client / location</th><th>Approved</th><th className="right">Score</th></tr></thead><tbody>
          {approved.data?.items.map((a: any) => <tr key={a.id} className="click" onClick={() => nav(`/audits/${a.id}`)}>
            <td className="nowrap"><b>{a.audit_code}</b></td><td>{a.location_name}<div className="small muted">{a.client_name} · {a.city}</div></td>
            <td className="small nowrap">{fmtDate(a.approved_at ?? a.submitted_at)}</td><td className="right nowrap">{pct(a.score_pct)} <ResultBadge result={a.result} /></td></tr>)}
        </tbody></table>
        {approved.data && !approved.data.items.length && <div className="empty">No approved audits yet</div>}
        {approved.data && <Pager page={page} pageSize={15} total={approved.data.total} onPage={setPage} />}
      </div>
    </>
  );
}
