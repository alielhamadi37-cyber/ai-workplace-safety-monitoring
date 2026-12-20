import { useEffect, useState } from "react";
import { NavLink } from "react-router-dom";
import logo from "../../assets/Logo.png";
import { getModelHealth } from "../../services/modelService";
import Icon from "../common/Icon";

const navigation = [
  { to: "/dashboard", label: "Dashboard", icon: "dashboard" },
  { to: "/monitoring", label: "Live monitoring", icon: "monitoring" },
  { to: "/incidents", label: "Incidents", icon: "incidents" },
  { to: "/analytics", label: "Analytics & reports", icon: "analytics" },
  { to: "/cameras", label: "Camera management", icon: "cameras" },
  { to: "/assistant", label: "AI assistant", icon: "assistant" },
  { to: "/settings", label: "Settings", icon: "settings" },
];

function Sidebar({ open, onNavigate }) {
  const [statusLabel, setStatusLabel] = useState("Checking AI readiness…");

  useEffect(() => {
    let active = true;
    getModelHealth()
      .then((health) => {
        if (!active) return;
        if (health.real_inference_available) {
          setStatusLabel("EXP04 model ready");
        } else if (health.status === "degraded" && !String(health.reason || "").includes("failed")) {
          // Files verified; the worker is idle and reloads on the next processing job.
          setStatusLabel("EXP04 ready · loads on next job");
        } else if (health.mock_inference_allowed) {
          setStatusLabel("AI absent · Mock permitted");
        } else {
          setStatusLabel("AI inference unavailable");
        }
      })
      .catch(() => {
        if (active) setStatusLabel("Backend offline · Demo only");
      });
    return () => { active = false; };
  }, []);

  return (
    <aside className={`sidebar ${open ? "sidebar--open" : ""}`} aria-label="Main navigation">
      <NavLink to="/dashboard" className="brand" onClick={onNavigate}>
        <img className="brand__logo" src={logo} alt="AI-based workplace safety monitoring logo" />
      </NavLink>

      <div className="sidebar__section-label">Workspace</div>
      <nav className="sidebar__nav">
        {navigation.map((item) => (
          <NavLink
            key={item.to}
            to={item.to}
            onClick={onNavigate}
            className={({ isActive }) => `sidebar__link ${isActive ? "active" : ""}`}
          >
            <Icon name={item.icon} size={17} />
            <span>{item.label}</span>
          </NavLink>
        ))}
      </nav>

      <div className="sidebar__footer">
        <div className="sidebar__system">
          <span className="sidebar__system-dot" />
          <span>{statusLabel}</span>
        </div>
        <div className="sidebar__version">EXP04 prototype · Human review required</div>
      </div>
    </aside>
  );
}

export default Sidebar;
