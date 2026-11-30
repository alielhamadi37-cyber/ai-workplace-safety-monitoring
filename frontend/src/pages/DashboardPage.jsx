import { useCallback, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { getDashboardData } from "../services/dashboardService";
import { getModelHealth } from "../services/modelService";
import { getSampleDashboardData } from "../data/sampleData";
import { formatDate, formatShortDate, isToday } from "../utils/format";
import { BarChart, TrendChart } from "../components/common/ChartCards";
import Icon from "../components/common/Icon";
import PageHeading from "../components/common/PageHeading";
import StatCard from "../components/common/StatCard";
import Alert from "../components/ui/Alert";
import Badge from "../components/ui/Badge";
import Button from "../components/ui/Button";
import Card, { CardHeader } from "../components/ui/Card";

function DashboardPage() {
  const [data, setData] = useState(null);
  const [modelHealth, setModelHealth] = useState(null);
  const [source, setSource] = useState("loading");
  const [error, setError] = useState("");
  const [refreshing, setRefreshing] = useState(false);

  const loadData = useCallback(async (isRefresh = false) => {
    if (isRefresh) setRefreshing(true);
    setError("");
    try {
      const [liveData, healthRes] = await Promise.all([
        getDashboardData(),
        getModelHealth().catch(() => null),
      ]);
      setData(liveData);
      setModelHealth(healthRes);
      setSource("api");
    } catch (requestError) {
      setData(getSampleDashboardData());
      setSource("sample");
      setError(requestError.message || "The API could not be reached.");
    } finally {
      setRefreshing(false);
    }
  }, []);

  useEffect(() => {
    let active = true;
    Promise.all([getDashboardData(), getModelHealth().catch(() => null)])
      .then(([liveData, healthRes]) => {
        if (active) {
          setData(liveData);
          setModelHealth(healthRes);
          setSource("api");
        }
      })
      .catch((requestError) => {
        if (active) {
          setData(getSampleDashboardData());
          setSource("sample");
          setError(requestError.message || "The API could not be reached.");
        }
      });
    return () => { active = false; };
  }, []);

  const todayCount = useMemo(
    () => (data?.incidents || []).filter((incident) => isToday(incident.timestamp)).length,
    [data],
  );
  const trend = useMemo(() => {
    if (!data) return [];
    const days = Array.from({ length: 7 }, (_, index) => {
      const day = new Date();
      day.setHours(0, 0, 0, 0);
      day.setDate(day.getDate() - (6 - index));
      const nextDay = new Date(day);
      nextDay.setDate(nextDay.getDate() + 1);
      return {
        label: formatShortDate(day),
        value: data.incidents.filter((incident) => {
          const timestamp = new Date(incident.timestamp);
          return timestamp >= day && timestamp < nextDay;
        }).length,
      };
    });
    return days;
  }, [data]);

  const total = data?.stats.total_incidents;
  const helmet = data?.stats.no_helmet;
  const vest = data?.stats.no_vest;
  const cameraStats = Object.entries(data?.stats.incidents_by_camera || {})
    .map(([label, value]) => ({ label, value }))
    .sort((a, b) => b.value - a.value);

  return (
    <>
      <PageHeading
        eyebrow="Site overview"
        title="Safety dashboard"
        description="A clear view of recorded PPE incidents, video processing readiness, and human-review status."
        actions={<Button variant="secondary" onClick={() => loadData(true)} loading={refreshing}><Icon name="refresh" size={15} /> Refresh</Button>}
      />

      <section className="dashboard-hero" aria-label="Safety operations overview">
        <div className="dashboard-hero__copy">
          <div className="dashboard-hero__eyebrow"><span className="dashboard-hero__pulse" /> SAFETY OPERATIONS · EXP04 PROTOTYPE</div>
          <h2>Build a clearer picture of site safety.</h2>
          <p>Review stored PPE incidents, inspect processed video sessions, and verify human review decisions.</p>
          <div className="dashboard-hero__footer">
            <span className="dashboard-hero__status">
              <span className="dashboard-hero__status-dot" />
              {modelHealth?.real_inference_available
                ? "EXP04 video inference ready"
                : modelHealth
                  ? `Real inference unavailable (${modelHealth.status})`
                  : "Service status unavailable"}
            </span>
            <Link to="/monitoring" className="dashboard-hero__link">Monitoring & Video Processing <Icon name="arrow" size={15} /></Link>
          </div>
        </div>
        <div className="dashboard-hero__graphic" aria-hidden="true">
          <span className="dashboard-hero__ring dashboard-hero__ring--outer" />
          <span className="dashboard-hero__ring dashboard-hero__ring--inner" />
          <span className="dashboard-hero__shield"><Icon name="shield" size={54} /></span>
          <span className="dashboard-hero__spark dashboard-hero__spark--one" />
          <span className="dashboard-hero__spark dashboard-hero__spark--two" />
        </div>
      </section>

      {source === "sample" && (
        <Alert type="warning" title="Sample data shown">
          The incident API is unavailable. These values are illustrative only and are not site detections. API error: {error}
        </Alert>
      )}
      {source === "api" && (
        <div className="row" style={{ marginBottom: 14, flexWrap: "wrap", gap: 8 }}>
          <Badge variant="success">Live API data</Badge>
          <Badge variant="warning">Human review required · Prototype</Badge>
          <span className="muted small-text">Today and trend counts are calculated from the latest 100 incidents returned by the API.</span>
        </div>
      )}

      {!data ? (
        <div className="loading-state"><span className="loading-spinner" /> Loading dashboard data…</div>
      ) : (
        <div className="content-grid">
          <div className="content-grid dashboard-stats">
            <StatCard label="Total incidents" value={total ?? "—"} note={source === "sample" ? "Illustrative sample" : "All recorded incidents"} icon="incidents" />
            <StatCard label="Incidents today" value={todayCount} note={source === "sample" ? "From sample records" : "Within latest 100 loaded"} icon="calendar" variant="info" />
            <StatCard label="No hardhat" value={helmet ?? "—"} note="NO_HELMET" icon="shield" variant="danger" />
            <StatCard label="No reflective vest" value={vest ?? "—"} note="NO_VEST" icon="worker" variant="success" />
            <StatCard
              label="AI Model Status"
              value={modelHealth?.real_inference_available ? "Ready" : modelHealth ? "Unavailable" : "—"}
              note={modelHealth ? `${modelHealth.status} · human review required` : "Health endpoint not reached"}
              icon="cameras"
              variant="info"
            />
          </div>

          <div className="content-grid grid-2">
            <TrendChart
              title="Incidents trend"
              description={source === "sample" ? "Sample records by day · last 7 days" : "Loaded incident records by day · last 7 days"}
              data={trend}
            />
            <BarChart
              title="Violation distribution"
              description={source === "sample" ? "Sample totals" : "All-time counts reported by API"}
              items={[
                { label: "No hardhat", value: helmet || 0 },
                { label: "No reflective vest", value: vest || 0 },
              ]}
            />
          </div>

          <div className="content-grid grid-2">
            <Card>
              <CardHeader
                title="Recent incidents"
                description={source === "sample" ? "Illustrative records · not actual detections" : "Latest recorded events"}
                action={<Link className="row muted small-text" to="/incidents">View all <Icon name="arrow" size={14} /></Link>}
              />
              <div className="table-wrap">
                <table className="data-table">
                  <thead><tr><th>Violation</th><th>Camera</th><th>Time</th></tr></thead>
                  <tbody>
                    {data.incidents.slice(0, 5).map((incident) => (
                      <tr key={incident.id}>
                        <td><Badge variant={incident.violation_type === "NO_HELMET" ? "danger" : "warning"}>{incident.violation_type}</Badge></td>
                        <td>{incident.camera_id}</td>
                        <td>{formatDate(incident.timestamp)}</td>
                      </tr>
                    ))}
                    {data.incidents.length === 0 && <tr><td colSpan="3"><div className="empty-state">No incidents recorded yet.</div></td></tr>}
                  </tbody>
                </table>
              </div>
            </Card>

            <Card>
              <CardHeader title="Camera status overview" description="Connection state is not exposed by the current API." />
              <div className="bar-list">
                {cameraStats.length > 0 ? cameraStats.slice(0, 4).map((camera) => (
                  <div className="row" key={camera.label} style={{ justifyContent: "space-between" }}>
                    <div className="row"><Icon name="cameras" size={15} /><span>{camera.label}</span></div>
                    <span className="row muted"><span>{camera.value} incidents</span><Badge variant="neutral">Unverified</Badge></span>
                  </div>
                )) : <div className="empty-state">No camera data has been reported.</div>}
                <div className="ui-alert ui-alert--info">
                  Camera connectivity: not reported by the backend. <Link to="/cameras">Manage local camera list</Link>
                </div>
              </div>
            </Card>
          </div>
        </div>
      )}
    </>
  );
}

export default DashboardPage;
