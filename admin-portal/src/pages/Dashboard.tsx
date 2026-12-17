import { useQuery } from "@tanstack/react-query";
import { Link, useNavigate } from "react-router-dom";
import { Brain, CheckCircle2, ClipboardList, Gauge, Hourglass, PlayCircle, Plus, Users } from "lucide-react";
import { api } from "../lib/api";
import { fmtDateTime, pct } from "../lib/format";
import { ErrorBox, ResultBadge, Stat, StatusBadge } from "../components/ui";
import { CountUp, PageHead, Ring, Skeleton } from "../components/system";
import { ScoreBars, ScoreTrend, StatusBar, VolumeChart } from "../components/charts";

export default function DashboardPage() {
  const nav = useNavigate();
  const s = useQuery({ queryKey: ["dashboard"], queryFn: () => api.get("/dashboard/summary"), refetchInterval: 60_000 });
  const t = useQuery({ queryKey: ["trends"], queryFn: () => api.get("/dashboard/trends"), refetchInterval: 120_000 });
  const ai = useQuery({ queryKey: ["ai-overview"], queryFn: () => api.get("/intelligence/overview"), refetchInterval: 120_000 });
  const recent = useQuery({ queryKey: ["audits", "recent-submitted"], queryFn: () => api.get("/audits", { status: "submitted,under_review", page_size: 6 }) });
  const overdue = useQuery({ queryKey: ["audits", "overdue"], queryFn: () => api.get("/audits", { overdue: true, page_size: 6 }) });
  const d = s.data;
  const now = new Date();
  return (
    <>
      <PageHead title={<>Command centre <span className="badge b-good b-live" style={{ verticalAlign: 4, marginLeft: 6 }}>Live</span></>}
        sub={`${now.toLocaleDateString("en-IN", { weekday: "long", day: "numeric", month: "long" })} · updates every minute`}>
        <Link className="btn" to="/monitor">Open live map</Link>
        <Link className="btn primary" to="/assignments?new=1"><Plus size={16} />New assignment</Link>
      </PageHead>
      <ErrorBox error={s.error} />
      <div className="grid g4 mb">
        {!d ? Array.from({ length: 8 }).map((_, i) => <div key={i} className="card"><Skeleton h={14} w="50%" /><div style={{ height: 12 }} /><Skeleton h={30} w="40%" /></div>) : <>
          <Stat icon={<ClipboardList size={16} />} label="Total audits" value={<CountUp value={d.total} />} sub={`${d.overdue} overdue`} />
          <Stat icon={<PlayCircle size={16} />} label="Active audits" value={<CountUp value={d.in_progress} />} sub="In progress in the field" />
          <Stat icon={<Hourglass size={16} />} label="Pending submissions" value={<CountUp value={d.pending} />} sub="Assigned or returned" alert={d.overdue > 0} />
          <Stat icon={<ClipboardList size={16} />} label="Awaiting review" value={<CountUp value={d.submitted} />} sub="Submitted by auditors" />
          <Stat icon={<CheckCircle2 size={16} />} label="Completed audits" value={<CountUp value={d.approved} />} sub={`${d.rejected} rejected`} />
          <Stat icon={<Gauge size={16} />} label="Average audit score" value={d.average_score_pct == null ? "—" : <CountUp value={d.average_score_pct} decimals={1} suffix="%" />} sub="Approved audits" />
          <Stat icon={<Users size={16} />} label="Active auditors" value={<CountUp value={d.active_auditors} />} sub={`${d.assigned_auditors} with assignments`} />
          <Stat ai icon={<Brain size={16} />} label="AI analysis status" value={ai.data ? (ai.data.ai_enabled ? "Active" : "Not active") : "…"}
            sub={ai.data ? (ai.data.ai_enabled ? `${ai.data.audits_analysed}/${ai.data.audits_submitted} audits analysed` : `${ai.data.audits_submitted} submitted audits will be analysed once enabled`) : ""} />
        </>}
      </div>

      <div className="grid g-2-1 mb">
        <div className="card"><div className="card-head"><h2>Audit volume, last 12 weeks</h2><span className="small muted">by week</span></div>{t.data ? <VolumeChart data={t.data} /> : <Skeleton h={240} />}</div>
        <div className="card">
          <div className="card-head"><h2>Portfolio health</h2></div>
          <div className="row" style={{ justifyContent: "center", margin: "6px 0 16px" }}>
            <Ring pct={d?.average_score_pct ?? 0} size={150} label={<div><div style={{ fontSize: 28, fontWeight: 800 }}>{d?.average_score_pct == null ? "—" : `${d.average_score_pct.toFixed(0)}%`}</div><div className="small muted">avg score</div></div>} />
          </div>
          <h3>Status mix</h3>{d && <StatusBar byStatus={d.by_status} />}
        </div>
      </div>

      <div className="grid g2 mb">
        <div className="card"><div className="card-head"><h2>Average score trend</h2></div>{t.data ? <ScoreTrend data={t.data} /> : <Skeleton h={240} />}</div>
        <div className="card"><div className="card-head"><h2>Client performance</h2><Link className="small" to="/reports">Reports →</Link></div>{d && <ScoreBars data={d.client_performance} nameKey="client" />}</div>
      </div>

      <div className="grid g3">
        <div className="card table-card"><div className="card-head" style={{ padding: "16px 16px 0" }}><h2>Awaiting review</h2><Link className="small" to="/review">All →</Link></div>
          <table><tbody>{recent.data?.items.map((a: any) => <tr key={a.id} className="click" onClick={() => nav(`/audits/${a.id}`)}>
            <td><b>{a.location_name}</b><div className="small muted">{a.audit_code} · {fmtDateTime(a.submitted_at)}</div></td>
            <td className="right"><div className="mono">{pct(a.score_pct)}</div><ResultBadge result={a.result} /></td></tr>)}</tbody></table>
          {recent.data && !recent.data.items.length && <div className="empty">Nothing waiting</div>}</div>
        <div className="card table-card"><div className="card-head" style={{ padding: "16px 16px 0" }}><h2>Overdue</h2><Link className="small" to="/audits?overdue=1">All →</Link></div>
          <table><tbody>{overdue.data?.items.map((a: any) => <tr key={a.id} className="click" onClick={() => nav(`/audits/${a.id}`)}>
            <td><b>{a.location_name}</b><div className="small muted">{a.auditors.map((x: any) => x.full_name).join(", ")}</div></td>
            <td className="right"><StatusBadge status={a.status} /><div className="small" style={{ color: "var(--bad)" }}>due {fmtDateTime(a.due_at)}</div></td></tr>)}</tbody></table>
          {overdue.data && !overdue.data.items.length && <div className="empty">No overdue audits</div>}</div>
        <div className="card"><div className="card-head"><h2>Auditor leaderboard</h2><Link className="small" to="/users">Auditors →</Link></div>
          {d?.auditor_performance.map((a: any, i: number) => <div key={a.user_code} className="row" style={{ padding: "8px 0", borderBottom: "1px solid var(--border)" }}>
            <span className="mono muted" style={{ width: 18 }}>{i + 1}</span><div className="avatar" style={{ width: 28, height: 28, fontSize: 11 }}>{a.auditor.split(" ").map((x: string) => x[0]).join("")}</div>
            <div style={{ flex: 1 }}>{a.auditor}<div className="small muted">{a.audits} audits</div></div><b className="mono">{pct(a.avg_score_pct)}</b></div>)}
        </div>
      </div>
    </>
  );
}
