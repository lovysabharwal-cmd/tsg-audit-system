import { ReactNode, useEffect, useState } from "react";
import { api } from "../lib/api";
import { STATUS_LABEL } from "../lib/format";

const STATUS_CLASS: Record<string, string> = {
  assigned: "b-neutral", in_progress: "b-info", submitted: "b-warn", under_review: "b-warn",
  approved: "b-good", rejected: "b-bad", returned: "b-bad", cancelled: "b-neutral",
};

export function StatusBadge({ status }: { status: string }) {
  return <span className={`badge ${STATUS_CLASS[status] ?? "b-neutral"}`}>{STATUS_LABEL[status] ?? status}</span>;
}

export function ResultBadge({ result }: { result?: string | null }) {
  if (!result) return null;
  return <span className={`badge ${result === "pass" ? "b-good" : "b-bad"}`}>{result === "pass" ? "Pass" : "Fail"}</span>;
}

export function Stat({ label, value, alert, icon, sub, ai }: { label: string; value: ReactNode; alert?: boolean; icon?: ReactNode; sub?: ReactNode; ai?: boolean }) {
  return <div className={`card metric interactive${alert ? " alert" : ""}${ai ? " ai" : ""}`}><div className="label">{icon && <span className="ico">{icon}</span>}{label}</div><div className="value">{value}</div>{sub && <div className="sub">{sub}</div>}</div>;
}

export function Modal({ title, onClose, children }: { title: string; onClose: () => void; children: ReactNode }) {
  useEffect(() => {
    const h = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", h);
    return () => window.removeEventListener("keydown", h);
  }, [onClose]);
  return (
    <div className="modal-back" onMouseDown={(e) => e.target === e.currentTarget && onClose()}>
      <div className="modal" role="dialog" aria-label={title}>
        <div className="row" style={{ justifyContent: "space-between", marginBottom: 14 }}>
          <h2 style={{ margin: 0 }}>{title}</h2>
          <button className="icon-btn" onClick={onClose} aria-label="Close">✕</button>
        </div>
        {children}
      </div>
    </div>
  );
}

export function ErrorBox({ error }: { error: unknown }) {
  if (!error) return null;
  return <div className="error">{error instanceof Error ? error.message : String(error)}</div>;
}

/** Evidence is served only through the authenticated API, so fetch it as a blob. */
export function useMediaUrl(id: string | null) {
  const [url, setUrl] = useState<string | null>(null);
  useEffect(() => {
    if (!id) return;
    let u: string | null = null;
    api.blob(`/media/${id}/file`).then((b) => { u = URL.createObjectURL(b); setUrl(u); }).catch(() => setUrl(null));
    return () => { if (u) URL.revokeObjectURL(u); };
  }, [id]);
  return url;
}

export function EvidenceImage({ id, onOpen }: { id: string; onOpen?: (url: string) => void }) {
  const url = useMediaUrl(id);
  return url ? <img className="thumb" src={url} alt="Audit evidence" onClick={() => onOpen?.(url)} /> : <div className="thumb" />;
}

export function EvidenceAudio({ id }: { id: string }) {
  const url = useMediaUrl(id);
  return url ? <audio controls src={url} style={{ width: "100%", maxWidth: 360 }} /> : <span className="muted small">Loading audio…</span>;
}

export function Pager({ page, pageSize, total, onPage }: { page: number; pageSize: number; total: number; onPage: (p: number) => void }) {
  const pages = Math.max(1, Math.ceil(total / pageSize));
  return (
    <div className="pager">
      <span className="muted small">{total} records</span>
      <div className="row">
        <button className="btn sm" disabled={page <= 1} onClick={() => onPage(page - 1)}>Previous</button>
        <span className="small">Page {page} of {pages}</span>
        <button className="btn sm" disabled={page >= pages} onClick={() => onPage(page + 1)}>Next</button>
      </div>
    </div>
  );
}
