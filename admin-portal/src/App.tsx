import { useSyncExternalStore } from "react";
import { Navigate, NavLink, Route, Routes, useNavigate } from "react-router-dom";
import { auth, logout } from "./lib/api";
import LoginPage from "./pages/Login";
import DashboardPage from "./pages/Dashboard";
import AuditsPage from "./pages/Audits";
import AuditDetailPage from "./pages/AuditDetail";
import MonitorPage from "./pages/Monitor";
import TemplatesPage, { TemplateView } from "./pages/Templates";
import ClientsPage from "./pages/Clients";
import LocationsPage from "./pages/Locations";
import UsersPage from "./pages/Users";
import ActivityPage from "./pages/Activity";
import TemplateBuilder from "./pages/TemplateBuilder";
import EvidencePage from "./pages/Evidence";
import RolesPage from "./pages/Roles";

const NAV: { to: string; label: string; perm: string; group?: string }[] = [
  { to: "/", label: "Dashboard", perm: "audits.view_all", group: "Overview" },
  { to: "/monitor", label: "Live monitoring", perm: "audits.monitor" },
  { to: "/audits", label: "Audits", perm: "audits.view_all", group: "Audits" },
  { to: "/review", label: "Review queue", perm: "audits.review" },
  { to: "/reports", label: "Approved reports", perm: "reports.view" },
  { to: "/evidence", label: "Evidence library", perm: "reports.view" },
  { to: "/templates", label: "Audit templates", perm: "templates.view", group: "Setup" },
  { to: "/clients", label: "Clients & brands", perm: "clients.view" },
  { to: "/locations", label: "Stores & dealers", perm: "clients.view" },
  { to: "/users", label: "Users & auditors", perm: "users.view" },
  { to: "/roles", label: "Roles & permissions", perm: "users.view" },
  { to: "/activity", label: "Activity log", perm: "activity.view", group: "System" },
];

function Shell({ children }: { children: React.ReactNode }) {
  const s = auth.get()!;
  const nav = useNavigate();
  return (
    <div className="shell">
      <aside className="sidebar">
        <div className="logo"><span className="mark">TSG</span><div>Audit Manager<small>Total Solutions Group</small></div></div>
        <nav>
          {NAV.filter((n) => auth.can(n.perm)).map((n) => (
            <div key={n.to}>
              {n.group && <div className="nav-group">{n.group}</div>}
              <NavLink to={n.to} end={n.to === "/"}>{n.label}</NavLink>
            </div>
          ))}
        </nav>
      </aside>
      <main className="main">
        <div className="row" style={{ justifyContent: "flex-end", marginBottom: 8 }}>
          <div className="userbox">
            <span><b>{s.user.full_name}</b> <span className="muted">· {s.user.role_name}</span></span>
            <button className="btn sm" onClick={async () => { await logout(); nav("/login"); }}>Log out</button>
          </div>
        </div>
        {children}
      </main>
    </div>
  );
}

export default function App() {
  const session = useSyncExternalStore(auth.subscribe, auth.get);
  if (!session) {
    return <Routes><Route path="*" element={<LoginPage />} /></Routes>;
  }
  if (session.user.role_code === "auditor") {
    return <div className="login-form"><div className="card"><h2>Use the mobile app</h2><p className="muted">Auditor accounts work in the TSG Auditor Android app.</p><button className="btn" onClick={() => logout()}>Log out</button></div></div>;
  }
  const home = auth.can("audits.view_all") ? <DashboardPage /> : <Navigate to="/reports" />;
  return (
    <Shell>
      <Routes>
        <Route path="/" element={home} />
        <Route path="/login" element={<Navigate to="/" />} />
        <Route path="/monitor" element={<MonitorPage />} />
        <Route path="/audits" element={<AuditsPage key="all" />} />
        <Route path="/review" element={<AuditsPage key="review" mode="review" />} />
        <Route path="/reports" element={<AuditsPage key="reports" mode="reports" />} />
        <Route path="/audits/:id" element={<AuditDetailPage />} />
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
        <Route path="*" element={<div className="empty">Page not found</div>} />
      </Routes>
    </Shell>
  );
}
