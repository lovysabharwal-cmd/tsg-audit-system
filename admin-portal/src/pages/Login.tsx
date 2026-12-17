import { FormEvent, useState } from "react";
import { api, login } from "../lib/api";
import logo from "../assets/tsg-logo.png";

export default function LoginPage() {
  const [mode, setMode] = useState<"login" | "forgot" | "reset">("login");
  const [id, setId] = useState("");
  const [pw, setPw] = useState("");
  const [token, setToken] = useState("");
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent) {
    e.preventDefault(); setErr(null); setMsg(null); setBusy(true);
    try {
      if (mode === "login") await login(id, pw);
      else if (mode === "forgot") {
        const r = await api.post("/auth/forgot-password", { identifier: id });
        setMsg(r.message);
        if (r.dev_reset_token) { setToken(r.dev_reset_token); setMode("reset"); setMsg("Development mode: reset token filled in for you."); }
      } else {
        const r = await api.post("/auth/reset-password", { token, new_password: pw });
        setMsg(r.message); setMode("login"); setPw("");
      }
    } catch (e) { setErr((e as Error).message); } finally { setBusy(false); }
  }

  return (
    <div className="login-wrap">
      <div className="login-hero">
        <div className="grid-lines" />
        <div className="brand" style={{ padding: 0 }}><img className="brand-mark" src={logo} alt="TSG logo" /><div className="brand-text"><b>Audit Intelligence</b><small>Total Solutions Group</small></div></div>
        <div>
          <h1>Smart audit<br /><span className="gradient-text">management, reimagined.</span></h1>
          <p style={{ color: "var(--text-2)", maxWidth: 440, fontSize: 16 }}>Assign audits, monitor field work live, review evidence and AI findings, and deliver client-ready reports.</p>
        </div>
        <div className="small muted">© {new Date().getFullYear()} Total Solutions Group</div>
      </div>
      <div className="login-form">
        <form className="card glass" onSubmit={submit} style={{ animation: "page-in .5s var(--ease)" }}>
          <h2>{mode === "login" ? "Sign in to the admin portal" : mode === "forgot" ? "Reset your password" : "Choose a new password"}</h2>
          {err && <div className="error">{err}</div>}
          {msg && <div className="success">{msg}</div>}
          <div className="grid" style={{ gap: 12 }}>
            {mode !== "reset" && <label className="field">Email, mobile or user ID<input value={id} onChange={(e) => setId(e.target.value)} autoComplete="username" required /></label>}
            {mode === "reset" && <label className="field">Reset token<input value={token} onChange={(e) => setToken(e.target.value)} required /></label>}
            {mode !== "forgot" && <label className="field">{mode === "reset" ? "New password" : "Password"}<input type="password" value={pw} onChange={(e) => setPw(e.target.value)} autoComplete={mode === "reset" ? "new-password" : "current-password"} required /></label>}
            <button className="btn primary" disabled={busy} style={{ justifyContent: "center" }}>{busy ? "Please wait…" : mode === "login" ? "Sign in" : mode === "forgot" ? "Send reset link" : "Update password"}</button>
            <button type="button" className="btn" style={{ border: 0, justifyContent: "center" }} onClick={() => { setMode(mode === "login" ? "forgot" : "login"); setErr(null); setMsg(null); }}>
              {mode === "login" ? "Forgot password?" : "Back to sign in"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
