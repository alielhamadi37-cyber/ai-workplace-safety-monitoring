import { NavLink } from "react-router-dom";
import logo from "../../assets/Logo.png";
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
          <span>Service status requires verification</span>
        </div>
        <div className="sidebar__version">Academic project · Frontend preview</div>
      </div>
    </aside>
  );
}

export default Sidebar;