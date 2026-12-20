import { useEffect, useState } from "react";
import { NavLink } from "react-router-dom";
import { getModelHealth } from "../../services/modelService";
import Icon from "../common/Icon";
import BrandMark from "./BrandMark";
import { useAuth } from "../../auth/useAuth";

const menu = [
  { to: "/dashboard", label: "Overview", icon: "dashboard" },
  { to: "/monitoring", label: "Monitoring", icon: "monitoring" },
  { to: "/incidents", label: "Incidents", icon: "incidents", showPending: true },
  { to: "/analytics", label: "Analytics", icon: "analytics" },
];

const others = [
  { to: "/cameras", label: "Cameras", icon: "cameras" },
  { to: "/assistant", label: "Assistant", icon: "assistant" },
  { to: "/settings", label: "Settings", icon: "settings" },
];

function modelStatus(health) {
  if (!health) return { tone: "neutral", label: "Checking model…" };
  if (health.real_inference_available) return { tone: "success", label: "EXP04 ready" };
  if (health.status === "degraded" && !String(health.reason || "").includes("failed")) {
    // Files verified; the worker is idle and reloads on the next processing job.
    return { tone: "success", label: "EXP04 · loads on next job" };
  }
  return { tone: "danger", label: "Inference unavailable" };
}

function SidebarLink({ item, onNavigate, pendingCount }) {
  return (
    <NavLink
      to={item.to}
      onClick={onNavigate}
      className={({ isActive }) => `sidebar__link ${isActive ? "active" : ""}`}
    >
      <Icon name={item.icon} size={18} />
      <span>{item.label}</span>
      {item.showPending && pendingCount > 0 && (
        <span className="sidebar__count" aria-label={`${pendingCount} pending review`}>
          {pendingCount > 99 ? "99+" : pendingCount}
        </span>
      )}
    </NavLink>
  );
}

function Sidebar({ open, onNavigate, pendingCount = 0 }) {
  const [health, setHealth] = useState(null);
  const [offline, setOffline] = useState(false);
  const { user, logout } = useAuth();
  const username = user?.username || "admin";

  useEffect(() => {
    let active = true;
    getModelHealth()
      .then((result) => { if (active) setHealth(result); })
      .catch(() => { if (active) setOffline(true); });
    return () => { active = false; };
  }, []);

  const status = offline ? { tone: "danger", label: "Backend offline" } : modelStatus(health);

  return (
    <aside className={`sidebar ${open ? "sidebar--open" : ""}`} aria-label="Main navigation">
      <NavLink to="/dashboard" className="brand" onClick={onNavigate} aria-label="SiteGuard home">
        <BrandMark size={28} />
        <span className="brand__name">SiteGuard</span>
      </NavLink>

      <div className="sidebar__section-label">Menu</div>
      <nav className="sidebar__nav">
        {menu.map((item) => (
          <SidebarLink key={item.to} item={item} onNavigate={onNavigate} pendingCount={pendingCount} />
        ))}
      </nav>

      <div className="sidebar__section-label">Others</div>
      <nav className="sidebar__nav" aria-label="Other pages">
        {others.map((item) => (
          <SidebarLink key={item.to} item={item} onNavigate={onNavigate} />
        ))}
      </nav>

      <div className="sidebar__footer">
        <div className="sidebar__model">
          <span className={`status-dot status-dot--${status.tone}`} />
          <div>
            <div className="sidebar__model-name">YOLO11n · EXP04</div>
            <div className="sidebar__model-status">{status.label}</div>
          </div>
        </div>
        <div className="sidebar__user">
          <span className="sidebar__avatar" aria-hidden="true">{username.slice(0, 2).toUpperCase()}</span>
          <div className="sidebar__user-info">
            <div className="sidebar__user-name">{username}</div>
            <div className="sidebar__user-role">Administrator</div>
          </div>
          <button type="button" className="icon-button sidebar__logout" onClick={logout} aria-label="Sign out" title="Sign out">
            <Icon name="logout" size={18} />
          </button>
        </div>
      </div>
    </aside>
  );
}

export default Sidebar;
