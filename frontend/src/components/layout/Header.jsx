import { useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import Icon from "../common/Icon";

const pageTitles = {
  "/dashboard": "Overview",
  "/monitoring": "Monitoring",
  "/incidents": "Incidents",
  "/analytics": "Analytics",
  "/cameras": "Cameras",
  "/assistant": "Assistant",
  "/settings": "Settings",
};

const todayLabel = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", year: "numeric" });

function Header({ onMenuClick, pendingCount = 0 }) {
  const { pathname } = useLocation();
  const navigate = useNavigate();
  const title = pageTitles[pathname] || "Overview";
  const [today] = useState(() => todayLabel.format(new Date()));

  return (
    <header className="topbar">
      <div className="topbar__left">
        <button type="button" className="icon-button mobile-menu" aria-label="Open navigation" onClick={onMenuClick}>
          <Icon name="menu" />
        </button>
        <nav className="topbar__breadcrumb" aria-label="Breadcrumb">
          <span>SiteGuard</span>
          <span aria-hidden="true">/</span>
          <span className="topbar__current" aria-current="page">{title}</span>
        </nav>
      </div>
      <div className="topbar__actions">
        <span className="date-chip">
          <Icon name="calendar" size={16} />
          <span className="date-chip__label">Today</span>
          <span className="date-chip__value">{today}</span>
        </span>
        <button
          type="button"
          className="icon-button"
          aria-label={pendingCount ? `Open incidents (${pendingCount} pending review)` : "Open incidents"}
          title={pendingCount ? `${pendingCount} incident(s) pending review` : "Review incidents"}
          onClick={() => navigate("/incidents")}
        >
          <Icon name="bell" size={18} />
          {pendingCount > 0 && (
            <span className="icon-button__badge" aria-hidden="true">{pendingCount > 99 ? "99+" : pendingCount}</span>
          )}
        </button>
        <button type="button" className="icon-button" aria-label="Open settings" onClick={() => navigate("/settings")}>
          <Icon name="settings" size={18} />
        </button>
      </div>
    </header>
  );
}

export default Header;
