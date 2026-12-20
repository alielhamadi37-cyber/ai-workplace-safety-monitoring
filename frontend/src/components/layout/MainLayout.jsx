import { useEffect, useState } from "react";
import { Outlet, useLocation, useNavigate } from "react-router-dom";
import Header from "./Header";
import Sidebar from "./Sidebar";
import { usePendingIncidentAlerts } from "../../hooks/usePendingIncidentAlerts";

function MainLayout() {
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const pendingCount = usePendingIncidentAlerts();
  const location = useLocation();
  const navigate = useNavigate();
  const [intro] = useState(() => Boolean(location.state?.intro));

  // After the login animation, forget the "intro" flag so a page reload does not replay it.
  useEffect(() => {
    if (!intro) return undefined;
    const timer = setTimeout(() => {
      navigate(location.pathname + location.search, { replace: true, state: null });
    }, 1200);
    return () => clearTimeout(timer);
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  function closeSidebar() {
    setSidebarOpen(false);
  }

  return (
    <div className={`app-shell ${intro ? "app-shell--intro" : ""}`}>
      {intro && <div className="iris-curtain iris-curtain--open" aria-hidden="true" />}
      <Sidebar open={sidebarOpen} onNavigate={closeSidebar} pendingCount={pendingCount} />
      <button
        type="button"
        className={`mobile-overlay ${sidebarOpen ? "mobile-overlay--visible" : ""}`}
        aria-label="Close navigation"
        onClick={closeSidebar}
      />
      <div className="main-column">
        <div className="main-sheet">
          <Header onMenuClick={() => setSidebarOpen(true)} pendingCount={pendingCount} />
          <main className="main-content">
            <Outlet />
          </main>
        </div>
      </div>
    </div>
  );
}

export default MainLayout;