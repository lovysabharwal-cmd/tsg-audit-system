import { useEffect, useState, useSyncExternalStore } from "react";
import { Navigate, NavLink, Route, Routes, useLocation, useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import {
  Activity, Bell, Brain, Building2, CalendarClock, ChevronsLeft, ChevronsRight, ClipboardCheck, ClipboardList, FileBarChart2,
  Images, LayoutDashboard, ListChecks, LogOut, Map, Menu, Moon, Search, Settings, ShieldCheck, Store, Sun, Users, Wrench,
} from "lucide-react";
import { api, auth, logout } from "./lib/api";
import { useTheme } from "./components/system";
import logo from "./assets/tsg-logo.png";
import LoginPage from "./pages/Login";
import DashboardPage from "./pages/Dashboard";
import AuditsPage from "./pages/Audits";
import AuditDetailPage from "./pages/AuditDetail";
import MonitorPage from "./pages/Monitor";
import TemplatesPage, { TemplateView } from "./pages/Templates";
import TemplateBuilder from "./pages/TemplateBuilder";
import ClientsPage from "./pages/Clients";
import LocationsPage from "./pages/Locations";
import UsersPage from "./pages/Users";
import ActivityPage from "./pages/Activity";
import EvidencePage from "./pages/Evidence";
import RolesPage from "./pages/Roles";
import IntelligencePage from "./pages/Intelligence";
import ActionsPage from "./pages/Actions";
import ReportsPage from "./pages/Reports";
import SettingsPage from "./pages/Settings";

type Item = { to: string; label: string; perm: string; icon: any; group?: string; badge?: string };
const NAV: Item[] = [
  { to: "/", label: "Overview", perm: "audits.view_all", icon: LayoutDashboard, group: "Command centre" },
  { to: "/monitor", label: "Live monitoring", perm: "audits.monitor", icon: Map },
  { to: "/audits", label: "Audit management", perm: "audits.view_all", icon: ClipboardList, group: "Audits" },
  { to: "/assignments", label: "Audit assignments", perm: "audits.assign", icon: CalendarClock },
  { to: "/review", label: "Review & approval", perm: "audits.review", icon: ClipboardCheck },
  { to: "/evidence", label: "Evidence gallery", perm: "reports.view", icon: Images },
  { to: "/intelligence", label: "AI intelligence centre", perm: "audits.view_all", icon: Brain, group: "Intelligence", badge: "Phase 3" },
  { to: "/reports", label: "Reports & analytics", perm: "reports.view", icon: FileBarChart2 },
  { to: "/actions", label: "Corrective actions", perm: "reports.view", icon: Wrench },
  { to: "/users", label: "Auditor management", perm: "users.view", icon: Users, group: "Setup" },
  { to: "/clients", label: "Client management", perm: "clients.view", icon: Building2 },
  { to: "/locations", label: "Stores & dealers", perm: "clients.view", icon: Store },
  { to: "/templates", label: "Audit templates", perm: "templates.view", icon: ListChecks },
  { to: "/roles", label: "Roles & permissions", perm: "users.view", icon: ShieldCheck, group: "System" },
  { to: "/activity", label: "Activity log", perm: "activity.view", icon: Activity },
  { to: "/settings", label: "System settings", perm: "", icon: Settings },
];

function Shell({ children }: { children: React.ReactNode }) {
  const s = auth.get()!;
  const nav = useNavigate();
  const loc = useLocation();
  const [theme, setTheme] = useTheme();
  const [collapsed, setCollapsed] = useState(() => localStorage.getItem("tsg.nav") === "collapsed");
  const [mobileOpen, setMobileOpen] = useState(false);
  const [q, setQ] = useState("");
  const notes = useQuery({ queryKey: ["notifications"], queryFn: () => api.get("/field/notifications", { unread_only: true }), refetchInterval: 60_000 });
  useEffect(() => setMobileOpen(false), [loc.pathname]);
  const toggle = () => { const c = !collapsed; setCollapsed(c); localStorage.setItem("tsg.nav", c ? "collapsed" : "open"); };
  const initials = s.user.full_name.split(" ").map((x) => x[0]).slice(0, 2).join("");
  return (
    <div className={`shell${collapsed ? " collapsed" : ""}${mobileOpen ? " mobile-open" : ""}`}>
      {mobileOpen && <div className="scrim" onClick={() => setMobileOpen(false)} />}
      <aside className="sidebar" aria-label="Main navigation">
        <div className="brand"><img className="brand-mark" src={logo} alt="TSG logo" /><div className="brand-text"><b>Audit Intelligence</b><small>Total Solutions Group</small></div></div>
        <nav className="nav">
          {NAV.filter((n) => !n.perm || auth.can(n.perm)).map((n) => (
            <div key={n.to}>
              {n.group && <div className="nav-group">{n.group}</div>}
              <NavLink to={n.to} end={n.to === "/"} title={n.label}><n.icon size={18} /><span className="label">{n.label}</span>{n.badge && <span className="soon">{n.badge}</span>}</NavLink>
            </div>
          ))}
        </nav>
        <div className="sidebar-foot nav">
          <a href="#" onClick={(e) => { e.preventDefault(); toggle(); }} className="desktop-only" title={collapsed ? "Expand menu" : "Collapse menu"}>
            {collapsed ? <ChevronsRight size={18} /> : <ChevronsLeft size={18} />}<span className="label">Collapse menu</span></a>
        </div>
      </aside>
      <div className="main">
        <header className="topbar-global">
          <button className="icon-btn mobile-only" onClick={() => setMobileOpen(true)} aria-label="Open menu"><Menu size={18} /></button>
          <form className="search" onSubmit={(e) => { e.preventDefault(); if (q.trim()) nav(`/audits?q=${encodeURIComponent(q.trim())}`); }}>
            <Search size={16} /><input placeholder="Search audit ID, store or code…" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search audits" />
          </form>
          <div style={{ flex: 1 }} />
          <button className="icon-btn" onClick={() => setTheme(theme === "dark" ? "light" : "dark")} aria-label="Switch theme" title={theme === "dark" ? "Light mode" : "Dark mode"}>
            {theme === "dark" ? <Sun size={18} /> : <Moon size={18} />}</button>
          <button className="icon-btn" aria-label="Notifications" title={`${notes.data?.length ?? 0} unread`} onClick={() => nav("/settings#notifications")}>
            <Bell size={18} />{!!notes.data?.length && <span className="dot" />}</button>
          <div className="row desktop-only" style={{ gap: 10 }}><div className="avatar">{initials}</div>
            <div style={{ lineHeight: 1.2 }}><div style={{ fontWeight: 600 }}>{s.user.full_name}</div><div className="small muted">{s.user.role_name}</div></div></div>
          <button className="icon-btn" onClick={async () => { await logout(); nav("/login"); }} aria-label="Log out" title="Log out"><LogOut size={18} /></button>
        </header>
        <div className="content" key={loc.pathname}>{children}</div>
      </div>
    </div>
  );
}

export default function App() {
  const session = useSyncExternalStore(auth.subscribe, auth.get);
  if (!session) return <Routes><Route path="*" element={<LoginPage />} /></Routes>;
  if (session.user.role_code === "auditor") {
    return <div className="login-form" style={{ minHeight: "100vh" }}><div className="card"><h2>Use the TSG Auditor app</h2><p className="muted">Auditor accounts work in the Android app.</p><button className="btn" onClick={() => logout()}>Log out</button></div></div>;
  }
  const home = auth.can("audits.view_all") ? <DashboardPage /> : <Navigate to="/reports" />;
  return (
    <Shell>
      <Routes>
        <Route path="/" element={home} />
        <Route path="/login" element={<Navigate to="/" />} />
        <Route path="/monitor" element={<MonitorPage />} />
        <Route path="/audits" element={<AuditsPage key="all" />} />
        <Route path="/assignments" element={<AuditsPage key="assign" mode="assignments" />} />
        <Route path="/review" element={<AuditsPage key="review" mode="review" />} />
        <Route path="/audits/:id" element={<AuditDetailPage />} />
        <Route path="/reports" element={<ReportsPage />} />
        <Route path="/intelligence" element={<IntelligencePage />} />
        <Route path="/actions" element={<ActionsPage />} />
        <Route path="/templates" element={<TemplatesPage />} />
        <Route path="/templates/new" element={<TemplateBuilder key="new" />} />
        <Route path="/templates/:id" element={<TemplateView />} />
        <Route path="/templates/:id/edit" element={<TemplateBuilder />} />
        <Route path="/clients" element={<ClientsPage />} />
        <Route path="/locations" element={<LocationsPage />} />
        <Route path="/users" element={<UsersPage />} />
        <Route path="/activity" element={<ActivityPage />} />
        <Route path="/evidence" element={<EvidencePage />} />
        <Route path="/roles" element={<RolesPage />} />
        <Route path="/settings" element={<SettingsPage />} />
        <Route path="*" element={<div className="empty">Page not found</div>} />
      </Routes>
    </Shell>
  );
}
