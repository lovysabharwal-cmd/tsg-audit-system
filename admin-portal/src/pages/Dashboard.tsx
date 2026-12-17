import { useQuery } from "@tanstack/react-query";
import { Bar, BarChart, CartesianGrid, LabelList, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Link } from "react-router-dom";
import { api } from "../lib/api";
import { pct } from "../lib/format";
import { ErrorBox, Stat } from "../components/ui";

type Summary = {
  total: number; assigned_auditors: number; active_auditors: number; in_progress: number; pending: number; submitted: number;
  approved: number; rejected: number; overdue: number; average_score_pct: number | null; by_status: Record<string, number>;
  client_performance: { client: string; audits: number; avg_score_pct: number | null }[];
  auditor_performance: { auditor: string; user_code: string; audits: number; avg_score_pct: number | null }[];
};

const axis = { fontSize: 12, fill: "#5d6779" };

function ScoreBars({ data, nameKey }: { data: any[]; nameKey: string }) {
  if (!data.length) return <div className="empty">No data yet</div>;
  return (
    <ResponsiveContainer width="100%" height={Math.max(160, data.length * 44)}>
      <BarChart data={data} layout="vertical" margin={{ left: 8, right: 48 }}>
        <CartesianGrid horizontal={false} stroke="#eef0f4" />
        <XAxis type="number" domain={[0, 100]} tick={axis} tickFormatter={(v) => `${v}%`} axisLine={false} tickLine={false} />
        <YAxis type="category" dataKey={nameKey} tick={axis} width={170} axisLine={false} tickLine={false} />
        <Tooltip cursor={{ fill: "#f4f6fa" }} formatter={(v: number) => [`${v?.toFixed(1)}%`, "Average score"]} />
        <Bar dataKey="avg_score_pct" fill="var(--series-1)" radius={[0, 4, 4, 0]} barSize={16} isAnimationActive={false}>
          <LabelList dataKey="avg_score_pct" position="right" formatter={(v: number) => (v == null ? "no score" : `${v.toFixed(0)}%`)} style={{ fontSize: 12, fill: "#1a2233" }} />
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}

export default function DashboardPage() {
  const q = useQuery({ queryKey: ["dashboard"], queryFn: () => api.get<Summary>("/dashboard/summary") });
  const s = q.data;
  return (
    <>
      <div className="topbar"><div><h1>Dashboard</h1><div className="muted">Audit operations across all clients</div></div>
        <Link className="btn primary" to="/audits?new=1">New assignment</Link></div>
      <ErrorBox error={q.error} />
      {s && (
        <>
          <div className="grid g4 mb">
            <Stat label="Total audits" value={s.total} />
            <Stat label="Pending (assigned or returned)" value={s.pending} />
            <Stat label="In progress" value={s.in_progress} />
            <Stat label="Awaiting review" value={s.submitted} />
            <Stat label="Approved" value={s.approved} />
            <Stat label="Rejected" value={s.rejected} />
            <Stat label="Overdue" value={s.overdue} alert={s.overdue > 0} />
            <Stat label="Average approved score" value={pct(s.average_score_pct)} />
          </div>
          <div className="grid g2 mb">
            <div className="card"><h2>Average score by client <span className="muted small">(all scored audits)</span></h2><ScoreBars data={s.client_performance} nameKey="client" /></div>
            <div className="card"><h2>Average score by auditor <span className="muted small">(all scored audits)</span></h2><ScoreBars data={s.auditor_performance} nameKey="auditor" /></div>
          </div>
          <div className="grid g2">
            <div className="card table-card"><table>
              <thead><tr><th>Client</th><th className="right">Audits</th><th className="right">Avg score</th></tr></thead>
              <tbody>{s.client_performance.map((c) => <tr key={c.client}><td>{c.client}</td><td className="right">{c.audits}</td><td className="right">{pct(c.avg_score_pct)}</td></tr>)}</tbody>
            </table></div>
            <div className="card table-card"><table>
              <thead><tr><th>Auditor</th><th className="right">Audits</th><th className="right">Avg score</th></tr></thead>
              <tbody>{s.auditor_performance.map((a) => <tr key={a.user_code}><td>{a.auditor} <span className="muted small">{a.user_code}</span></td><td className="right">{a.audits}</td><td className="right">{pct(a.avg_score_pct)}</td></tr>)}</tbody>
            </table></div>
          </div>
        </>
      )}
    </>
  );
}
