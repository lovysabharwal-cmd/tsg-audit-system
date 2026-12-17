import { useQuery, useQueryClient } from "@tanstack/react-query";
import { FormEvent, useState } from "react";
import { Bell, KeyRound, LogOut, Moon, Palette, Sun, UserRound } from "lucide-react";
import { api, auth } from "../lib/api";
import { fmtDateTime } from "../lib/format";
import { ErrorBox } from "../components/ui";
import { PageHead, useTheme, useToast } from "../components/system";

export default function SettingsPage() {
  const [theme, setTheme] = useTheme();
  const toast = useToast();
  const qc = useQueryClient();
  const me = auth.get()?.user;
  const [profile, setProfile] = useState({ full_name: me?.full_name ?? "", phone: me?.phone ?? "" });
  const [pw, setPw] = useState({ current_password: "", new_password: "", confirm: "" });
  const [err, setErr] = useState<unknown>(null);
  const notes = useQuery({ queryKey: ["notifications", "all"], queryFn: () => api.get("/field/notifications") });

  async function saveProfile(e: FormEvent) {
    e.preventDefault(); setErr(null);
    try {
      const u = await api.patch("/auth/me", { full_name: profile.full_name, phone: profile.phone || null });
      const s = auth.get(); if (s) auth.set({ ...s, user: { ...s.user, ...u } });
      toast("success", "Profile saved");
    } catch (x) { setErr(x); }
  }
  async function changePw(e: FormEvent) {
    e.preventDefault(); setErr(null);
    if (pw.new_password !== pw.confirm) { toast("error", "The new passwords do not match"); return; }
    try {
      await api.post("/auth/change-password", { current_password: pw.current_password, new_password: pw.new_password });
      setPw({ current_password: "", new_password: "", confirm: "" }); toast("success", "Password changed");
    } catch (x) { setErr(x); }
  }
  async function logoutAll() {
    try { await api.post("/auth/logout-all", {}); auth.set(null); } catch (x) { setErr(x); }
  }
  async function readAll() {
    try { await api.post("/field/notifications/read-all", {}); qc.invalidateQueries({ queryKey: ["notifications"] }); } catch (x) { setErr(x); }
  }
  return (
    <>
      <PageHead title="System settings" sub="Your profile, appearance, security and notifications" />
      <ErrorBox error={err} />
      <div className="grid g2">
        <div className="card">
          <div className="card-head"><h2><Palette size={18} style={{ verticalAlign: -3 }} /> Appearance</h2></div>
          <div className="row">
            <button className={`btn${theme === "dark" ? " primary" : ""}`} onClick={() => setTheme("dark")}><Moon size={16} />Dark</button>
            <button className={`btn${theme === "light" ? " primary" : ""}`} onClick={() => setTheme("light")}><Sun size={16} />Light</button>
          </div>
          <div className="small muted" style={{ marginTop: 10 }}>Saved on this browser.</div>
        </div>
        <div className="card">
          <div className="card-head"><h2><UserRound size={18} style={{ verticalAlign: -3 }} /> Profile</h2><span className="badge b-neutral">{me?.role_name}</span></div>
          <form className="form-grid" onSubmit={saveProfile}>
            <label className="field">Full name<input value={profile.full_name} onChange={(e) => setProfile({ ...profile, full_name: e.target.value })} required minLength={2} /></label>
            <label className="field">Phone<input value={profile.phone} onChange={(e) => setProfile({ ...profile, phone: e.target.value })} /></label>
            <label className="field full">Email<input value={me?.email ?? ""} disabled /></label>
            <div className="full"><button className="btn primary">Save profile</button></div>
          </form>
        </div>
        <div className="card">
          <div className="card-head"><h2><KeyRound size={18} style={{ verticalAlign: -3 }} /> Password and sessions</h2></div>
          <form className="form-grid" onSubmit={changePw}>
            <label className="field full">Current password<input type="password" autoComplete="current-password" value={pw.current_password} onChange={(e) => setPw({ ...pw, current_password: e.target.value })} required /></label>
            <label className="field">New password<input type="password" autoComplete="new-password" value={pw.new_password} onChange={(e) => setPw({ ...pw, new_password: e.target.value })} required minLength={8} /></label>
            <label className="field">Confirm<input type="password" autoComplete="new-password" value={pw.confirm} onChange={(e) => setPw({ ...pw, confirm: e.target.value })} required /></label>
            <div className="full small muted">At least 8 characters, with letters and numbers.</div>
            <div className="full row"><button className="btn primary">Change password</button>
              <button type="button" className="btn danger" onClick={logoutAll}><LogOut size={16} />Sign out of all devices</button></div>
          </form>
        </div>
        <div className="card">
          <div className="card-head"><h2><Bell size={18} style={{ verticalAlign: -3 }} /> Notifications</h2>{!!notes.data?.some((n: any) => !n.read) && <button className="btn sm" onClick={readAll}>Mark all read</button>}</div>
          {notes.data && !notes.data.length && <div className="empty">No notifications</div>}
          <div style={{ maxHeight: 320, overflow: "auto" }}>
            {notes.data?.map((n: any) => <div key={n.id} style={{ padding: "8px 0", borderBottom: "1px solid var(--border)", opacity: n.read ? 0.65 : 1 }}>
              <div className="row" style={{ justifyContent: "space-between" }}><b>{n.title}</b><span className="small muted nowrap">{fmtDateTime(n.created_at)}</span></div>
              {n.body && <div className="small muted">{n.body}</div>}</div>)}
          </div>
        </div>
      </div>
    </>
  );
}
