import { useQuery } from "@tanstack/react-query";
import { api } from "../lib/api";
import { fmtDateTime } from "../lib/format";
import { ErrorBox } from "../components/ui";

export default function ActivityPage() {
  const q = useQuery({ queryKey: ["activity"], queryFn: () => api.get("/activity", { limit: 200 }) });
  return (
    <>
      <div className="topbar"><div><h1>Activity log</h1><div className="muted">Security and data changes across the system (latest 200)</div></div></div>
      <ErrorBox error={q.error} />
      <div className="card table-card"><table>
        <thead><tr><th>Time</th><th>User</th><th>Action</th><th>Record</th><th>IP</th></tr></thead>
        <tbody>{q.data?.map((a: any, i: number) => <tr key={i}><td className="small nowrap">{fmtDateTime(a.at)}</td><td className="small">{a.actor || "—"}</td><td><code>{a.action}</code></td>
          <td className="small">{a.entity_type} {a.entity_id?.slice(0, 8)}</td><td className="small">{a.ip || "—"}</td></tr>)}</tbody></table></div>
    </>
  );
}
