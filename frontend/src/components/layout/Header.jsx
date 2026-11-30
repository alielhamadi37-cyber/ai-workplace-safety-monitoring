import { useLocation, useNavigate } from "react-router-dom";
import Icon from "../common/Icon";

const pageTitles = {
  "/dashboard": "Dashboard",
  "/monitoring": "Live monitoring",
  "/incidents": "Incident management",
  "/analytics": "Analytics & reports",
  "/cameras": "Camera management",
  "/assistant": "AI assistant",
  "/settings": "Settings",
};

function Header({ onMenuClick }) {
  const { pathname } = useLocation();
  const navigate = useNavigate();
  const title = pageTitles[pathname] || "Dashboard";

  return (
    <header className="topbar">
      <div className="topbar__left">
        <button type="button" className="icon-button mobile-menu" aria-label="Open navigation" onClick={onMenuClick}>
          <Icon name="menu" />
        </button>
        <div>
          <div className="topbar__title">{title}</div>
          <div className="topbar__breadcrumb">Workspace <span aria-hidden="true">/</span> {title}</div>
        </div>
      </div>
      <div className="topbar__actions">
        <button
          type="button"
          className="icon-button"
          aria-label="Open incidents"
          title="Review incidents"
          onClick={() => navigate("/incidents")}
        >
          <Icon name="bell" size={18} />
        </button>
        <div className="profile-chip" aria-label="User profile placeholder">
          <span className="profile-chip__avatar">SA</span>
          <span className="topbar__profile-text">
            <span className="profile-chip__name">Safety Admin</span>
            <span className="profile-chip__role">Project workspace</span>
          </span>
        </div>
      </div>
    </header>
  );
}

export default Header;