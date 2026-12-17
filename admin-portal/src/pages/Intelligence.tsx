import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { AudioLines, Brain, Camera, FileText, ShieldAlert, Sparkles } from "lucide-react";
import { api } from "../lib/api";
import { fmtDateTime } from "../lib/format";
import { ErrorBox, Stat } from "../components/ui";
import { CountUp, NotYetActive, PageHead, Skeleton } from "../components/system";

const SEV = ["critical", "high", "medium", "low"];
const SEV_CLASS: Record<string, string> = { critical: "b-bad", high: "b-bad", medium: "b-warn", low: "b-neutral" };

export default function IntelligencePage() {
  const o = useQuery({ queryKey: ["ai-overview"], queryFn: () => api.get("/intelligence/overview") });
  const f = useQuery({ queryKey: ["findings", "ai"], queryFn: () => api.get("/findings", { source: "ai", limit: 30 }) });
  const d = o.data;
  const on = !!d?.ai_enabled;
  const stages = d ? [
    { icon: Camera, name: "Photo analysis", done: d.photos_analysed, total: d.photos, what: "Checks shelves, hygiene, branding and safety in each photo" },
    { icon: AudioLines, name: "Voice transcription", done: d.recordings_transcribed, total: d.recordings, what: "Turns voice notes into English or Hindi text (Whisper)" },
    { icon: Sparkles, name: "Suggested findings", done: d.ai_findings, total: null, what: "Suggests findings for a reviewer to accept or dismiss" },
    { icon: FileText, name: "Audit summary", done: d.audits_analysed, total: d.audits_submitted, what: "Writes an executive summary for each submitted audit" },
  ] : [];
  return (
    <>
      <PageHead title={<><span className="gradient-text">AI intelligence centre</span> <span className="badge b-ai" style={{ verticalAlign: 4 }}>{on ? "Active" : "Phase 3"}</span></>}
        sub="Photo analysis, voice transcription and AI summaries for submitted audits" />
      <ErrorBox error={o.error} />
      {d && !on && <div className="mb"><NotYetActive>
        <b>AI analysis is not switched on yet.</b> It arrives in Phase 3 (Claude for photos and summaries, Whisper for English and Hindi voice notes).
        The numbers below are real: they show the evidence already collected that will be analysed once it is enabled. Nothing on this page is simulated.
      </NotYetActive></div>}
      <div className="grid g4 mb">
        {!d ? Array.from({ length: 4 }).map((_, i) => <div key={i} className="card"><Skeleton h={50} /></div>) : <>
          <Stat ai icon={<Brain size={16} />} label="Pipeline status" value={on ? "Running" : "Not active"} sub={Object.keys(d.jobs).length ? Object.entries(d.jobs).map(([k, v]) => `${v} ${k}`).join(" · ") : "No AI jobs yet"} />
          <Stat icon={<Camera size={16} />} label="Photos collected" value={<CountUp value={d.photos} />} sub={`${d.photos_analysed} analysed`} />
          <Stat icon={<AudioLines size={16} />} label="Voice notes" value={<CountUp value={d.recordings} />} sub={`${d.recordings_transcribed} transcribed`} />
          <Stat icon={<FileText size={16} />} label="Submitted audits" value={<CountUp value={d.audits_submitted} />} sub={`${d.audits_analysed} with an AI summary`} />
        </>}
      </div>

      <div className="card mb">
        <div className="card-head"><h2>Analysis pipeline</h2><span className="small muted">What happens to evidence after an audit is submitted</span></div>
        <div className="pipeline">
          {stages.map((s) => {
            const pctDone = s.total ? Math.round((s.done / s.total) * 100) : null;
            return <div key={s.name} className={`stage${on ? " on" : ""}`}>
              <div className="row"><span className="ico"><s.icon size={18} /></span><b>{s.name}</b></div>
              <div className="small muted" style={{ margin: "6px 0 10px" }}>{s.what}</div>
              <div className="row" style={{ justifyContent: "space-between" }}>
                <span className="mono">{s.done}{s.total != null ? ` / ${s.total}` : ""}</span>
                <span className={`badge ${on ? "b-good" : "b-neutral"}`}>{on ? "Active" : "Waiting for Phase 3"}</span>
              </div>
              {pctDone != null && <div className="bar" style={{ marginTop: 8 }}><span style={{ width: `${pctDone}%` }} /></div>}
            </div>;
          })}
        </div>
        <div className="small muted" style={{ marginTop: 12 }}>
          AI suggestions never change the official score. Scores come only from the rule-based scoring engine, and every AI finding is labelled and must be accepted by a reviewer.
        </div>
      </div>

      <div className="grid g2">
        <div className="card">
          <div className="card-head"><h2><ShieldAlert size={18} style={{ verticalAlign: -3 }} /> Most frequent critical failures</h2><span className="badge b-neutral">Rule-based</span></div>
          {d && !d.rule_based_critical_failures.length && <div className="empty">No critical failures recorded</div>}
          {d?.rule_based_critical_failures.map((c: any) => {
            const max = d.rule_based_critical_failures[0].count;
            return <div key={c.code} style={{ padding: "8px 0", borderBottom: "1px solid var(--border)" }}>
              <div className="row" style={{ justifyContent: "space-between" }}><span><span className="mono muted">{c.code}</span> {c.text}</span><b className="mono">{c.count}</b></div>
              <div className="bar thin" style={{ marginTop: 6 }}><span style={{ width: `${(c.count / max) * 100}%`, background: "var(--bad)" }} /></div>
            </div>;
          })}
        </div>
        <div className="card">
          <div className="card-head"><h2>Findings by severity</h2><span className="small muted">Reviewer and AI findings</span></div>
          {d && !d.findings_total && <div className="empty">No findings recorded yet</div>}
          {d && d.findings_total > 0 && SEV.filter((s) => d.findings_by_severity[s]).map((s) =>
            <div key={s} className="row" style={{ padding: "8px 0", borderBottom: "1px solid var(--border)", justifyContent: "space-between" }}>
              <span className={`badge ${SEV_CLASS[s]}`}>{s}</span><b className="mono">{d.findings_by_severity[s]}</b></div>)}
        </div>
      </div>

      <div className="card table-card" style={{ marginTop: 16 }}>
        <div className="card-head" style={{ padding: "16px 16px 0" }}><h2>Latest AI-suggested findings</h2></div>
        {f.data && !f.data.length && <div className="empty">{on ? "No AI findings yet" : "AI findings will appear here once analysis is switched on"}</div>}
        {!!f.data?.length && <table><thead><tr><th>Audit</th><th>Finding</th><th>Severity</th><th>Status</th><th>When</th></tr></thead><tbody>
          {f.data.map((x: any) => <tr key={x.id}><td><Link to={`/audits/${x.audit_id}`}>{x.audit_code}</Link><div className="small muted">{x.location_name}</div></td>
            <td><span className="badge b-ai">AI</span> {x.title}</td><td><span className={`badge ${SEV_CLASS[x.severity] ?? "b-neutral"}`}>{x.severity}</span></td>
            <td className="small">{x.status}</td><td className="small nowrap">{fmtDateTime(x.created_at)}</td></tr>)}</tbody></table>}
      </div>
    </>
  );
}
