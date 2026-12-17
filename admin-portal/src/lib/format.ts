export const fmtDate = (s?: string | null) => (s ? new Date(s).toLocaleDateString("en-IN", { day: "2-digit", month: "short", year: "numeric" }) : "—");
export const fmtDateTime = (s?: string | null) => (s ? new Date(s).toLocaleString("en-IN", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" }) : "—");
export const pct = (n?: number | null) => (n === null || n === undefined ? "—" : `${n.toFixed(1)}%`);
export const STATUS_LABEL: Record<string, string> = {
  assigned: "Assigned", in_progress: "In progress", submitted: "Submitted", under_review: "Under review",
  approved: "Approved", rejected: "Rejected", returned: "Returned", cancelled: "Cancelled",
};
