import { useState } from "react";
import { Outlet } from "react-router-dom";
import Header from "./Header";
import Sidebar from "./Sidebar";
import { usePendingIncidentAlerts } from "../../hooks/usePendingIncidentAlerts";

function MainLayout() {
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const pendingCount = usePendingIncidentAlerts();

  function closeSidebar() {
    setSidebarOpen(false);
  }

  return (
    <div className="app-shell">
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