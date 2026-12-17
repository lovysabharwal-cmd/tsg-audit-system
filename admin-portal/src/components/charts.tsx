import { Area, AreaChart, Bar, BarChart, CartesianGrid, LabelList, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { STATUS_LABEL } from "../lib/format";

const axis = { fontSize: 11, fill: "var(--axis)" };
const wk = (d: string) => new Date(d).toLocaleDateString("en-IN", { day: "numeric", month: "short" });

function Tip({ active, payload, label, fmt }: any) {
  if (!active || !payload?.length) return null;
  return <div className="chart-tip"><div className="muted small">{fmt ? fmt(label) : label}</div>
    {payload.map((p: any) => <div key={p.dataKey}><i style={{ display: "inline-block", width: 8, height: 8, borderRadius: 2, background: p.color, marginRight: 6 }} />{p.name}: <b>{p.value ?? "—"}{p.unit ?? ""}</b></div>)}</div>;
}

/** Two series, one axis (counts): scheduled vs submitted per week. */
export function VolumeChart({ data }: { data: any[] }) {
  return (
    <ResponsiveContainer width="100%" height={240}>
      <BarChart data={data} barGap={2} margin={{ top: 8, right: 8, left: -18 }}>
        <CartesianGrid vertical={false} stroke="var(--grid)" />
        <XAxis dataKey="week" tickFormatter={wk} tick={axis} axisLine={false} tickLine={false} />
        <YAxis allowDecimals={false} tick={axis} axisLine={false} tickLine={false} />
        <Tooltip cursor={{ fill: "var(--neutral-bg)" }} content={<Tip fmt={(l: string) => `Week of ${wk(l)}`} />} />
        <Legend iconType="square" iconSize={10} wrapperStyle={{ fontSize: 12, color: "var(--text-2)" }} />
        <Bar name="Scheduled" dataKey="scheduled" fill="var(--series-1)" radius={[4, 4, 0, 0]} maxBarSize={18} isAnimationActive animationDuration={700} />
        <Bar name="Submitted" dataKey="submitted" fill="var(--series-2)" radius={[4, 4, 0, 0]} maxBarSize={18} isAnimationActive animationDuration={700} />
      </BarChart>
    </ResponsiveContainer>
  );
}

export function ScoreTrend({ data }: { data: any[] }) {
  const has = data.some((d) => d.avg_score_pct != null);
  if (!has) return <div className="empty">Scores appear once audits are submitted</div>;
  return (
    <ResponsiveContainer width="100%" height={240}>
      <AreaChart data={data} margin={{ top: 8, right: 8, left: -18 }}>
        <defs><linearGradient id="sg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor="var(--series-1)" stopOpacity={0.35} /><stop offset="1" stopColor="var(--series-1)" stopOpacity={0} /></linearGradient></defs>
        <CartesianGrid vertical={false} stroke="var(--grid)" />
        <XAxis dataKey="week" tickFormatter={wk} tick={axis} axisLine={false} tickLine={false} />
        <YAxis domain={[0, 100]} tickFormatter={(v) => `${v}%`} tick={axis} axisLine={false} tickLine={false} />
        <Tooltip content={<Tip fmt={(l: string) => `Week of ${wk(l)}`} />} />
        <Area name="Average score" unit="%" type="monotone" dataKey="avg_score_pct" animationDuration={700} stroke="var(--series-1)" strokeWidth={2} fill="url(#sg)" connectNulls
          dot={{ r: 4, fill: "var(--series-1)", stroke: "var(--surface-solid)", strokeWidth: 2 }} activeDot={{ r: 6 }} />
      </AreaChart>
    </ResponsiveContainer>
  );
}

export function ScoreBars({ data, nameKey }: { data: any[]; nameKey: string }) {
  if (!data.length) return <div className="empty">No data yet</div>;
  return (
    <ResponsiveContainer width="100%" height={Math.max(150, data.length * 42)}>
      <BarChart data={data} layout="vertical" margin={{ left: 0, right: 56 }}>
        <CartesianGrid horizontal={false} stroke="var(--grid)" />
        <XAxis type="number" domain={[0, 100]} tick={axis} tickFormatter={(v) => `${v}%`} axisLine={false} tickLine={false} />
        <YAxis type="category" dataKey={nameKey} tick={{ ...axis, fill: "var(--text-2)" }} width={160} axisLine={false} tickLine={false} />
        <Tooltip cursor={{ fill: "var(--neutral-bg)" }} content={<Tip />} />
        <Bar name="Average score" unit="%" dataKey="avg_score_pct" fill="var(--series-1)" radius={[0, 4, 4, 0]} barSize={14}>
          <LabelList dataKey="avg_score_pct" position="right" formatter={(v: number) => (v == null ? "not scored" : `${v.toFixed(0)}%`)} style={{ fontSize: 12, fill: "var(--text)" }} />
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}

// Status is state, so it uses the status colours, always with a text label (never colour alone).
const STATUS_COLOR: Record<string, string> = {
  assigned: "var(--muted)", in_progress: "var(--info)", returned: "var(--bad)", submitted: "var(--warn)",
  under_review: "var(--warn)", approved: "var(--good)", rejected: "var(--bad)", cancelled: "var(--neutral-bg)",
};
export function StatusBar({ byStatus }: { byStatus: Record<string, number> }) {
  const entries = Object.entries(byStatus).filter(([, n]) => n > 0);
  const total = entries.reduce((s, [, n]) => s + n, 0);
  if (!total) return <div className="empty">No audits yet</div>;
  return (
    <>
      <div className="segbar" role="img" aria-label={entries.map(([k, n]) => `${STATUS_LABEL[k]} ${n}`).join(", ")}>
        {entries.map(([k, n]) => <span key={k} title={`${STATUS_LABEL[k] ?? k}: ${n}`} style={{ flexGrow: n, background: STATUS_COLOR[k] }} />)}
      </div>
      <div className="legend">{entries.map(([k, n]) => <span key={k}><i style={{ background: STATUS_COLOR[k] }} />{STATUS_LABEL[k] ?? k} <b>{n}</b></span>)}</div>
    </>
  );
}
