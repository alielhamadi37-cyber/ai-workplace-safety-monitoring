import { useEffect, useState } from "react";
import PageHeading from "../components/common/PageHeading";
import Icon from "../components/common/Icon";
import Alert from "../components/ui/Alert";
import Badge from "../components/ui/Badge";
import Button from "../components/ui/Button";
import Card, { CardHeader } from "../components/ui/Card";
import { useToast } from "../hooks/useToast";
import { getApiHealth } from "../services/dashboardService";
import { getApiBaseUrl } from "../services/api";

const preferencesKey = "siteguard.preferences";
const defaultPreferences = { incidentAlerts: true, dailySummary: false, compactDensity: false };

function getInitialPreferences() {
  try {
    const stored = window.localStorage.getItem(preferencesKey);
    return { preferences: stored ? { ...defaultPreferences, ...JSON.parse(stored) } : defaultPreferences, error: "" };
  } catch (error) {
    return { preferences: defaultPreferences, error: `Saved browser preferences could not be loaded: ${error.message}` };
  }
}

function PreferenceToggle({ title, description, checked, onChange }) {
  return (
    <div className="toggle-row">
      <div><div className="toggle-row__title">{title}</div><div className="toggle-row__description">{description}</div></div>
      <button type="button" role="switch" aria-checked={checked} className="switch" aria-label={title} onClick={onChange} />
    </div>
  );
}

function SettingsPage() {
  const notify = useToast();
  const [preferenceState, setPreferenceState] = useState(getInitialPreferences);
  const { preferences } = preferenceState;
  const [preferenceError, setPreferenceError] = useState(preferenceState.error);
  const [health, setHealth] = useState(null);
  const [healthError, setHealthError] = useState("");
  const [checking, setChecking] = useState(false);

  useEffect(() => {
    document.documentElement.dataset.density = preferences.compactDensity ? "compact" : "comfortable";
  }, [preferences.compactDensity]);

  async function checkConnection() {
    setChecking(true);
    setHealthError("");
    try {
      const result = await getApiHealth();
      setHealth(result);
    } catch (error) {
      setHealth(null);
      setHealthError(error.message || "Could not connect to API health endpoint.");
    } finally {
      setChecking(false);
    }
  }

  function updatePreference(key) {
    const updated = { ...preferences, [key]: !preferences[key] };
    try {
      window.localStorage.setItem(preferencesKey, JSON.stringify(updated));
      setPreferenceState({ preferences: updated, error: "" });
      setPreferenceError("");
      notify("Preference saved in this browser only.", "success");
    } catch (error) {
      setPreferenceError(`Preference could not be saved: ${error.message}`);
    }
  }

  const isHealthy = health?.status === "healthy" && health?.database === "connected";

  return (
    <>
      <PageHeading
        eyebrow="Workspace configuration"
        title="Settings"
        description="Review connection status and browser-local preferences. Unsupported backend settings are clearly marked."
        actions={<Button variant="secondary" onClick={checkConnection} loading={checking}><Icon name="refresh" size={15} /> Check API</Button>}
      />

      {preferenceError && <Alert type="danger" title="Preference storage error">{preferenceError}</Alert>}
      {healthError && <Alert type="danger" title="API connection failed">{healthError}</Alert>}

      <div className="content-grid grid-2">
        <Card>
          <CardHeader title="Application preferences" description="These options are stored in this browser and do not change backend behavior." />
          <div className="ui-card__body">
            <PreferenceToggle title="Incident notification preference" description="Local preference only; no alert delivery endpoint is available." checked={preferences.incidentAlerts} onChange={() => updatePreference("incidentAlerts")} />
            <PreferenceToggle title="Daily summary preference" description="Does not generate or send a report without a configured service." checked={preferences.dailySummary} onChange={() => updatePreference("dailySummary")} />
            <PreferenceToggle title="Compact layout" description="Reduce table row spacing in this browser; the layout remains responsive." checked={preferences.compactDensity} onChange={() => updatePreference("compactDensity")} />
          </div>
        </Card>

        <Card>
          <CardHeader title="Detection configuration" description="Detection is managed by the computer-vision service." />
          <div className="ui-card__body stack">
            <div className="row" style={{ justifyContent: "space-between" }}><span>Confidence threshold</span><Badge variant="neutral">Not reported</Badge></div>
            <p className="muted small-text">The backend exposes no confidence configuration endpoint. YOLO remains responsible for safety detection decisions.</p>
            <div className="row" style={{ justifyContent: "space-between" }}><span>Alert delivery</span><Badge variant="warning">Not configured</Badge></div>
            <p className="muted small-text">Notification preferences above are local UI preferences and do not send alerts.</p>
          </div>
        </Card>

        <Card>
          <CardHeader title="API connection" description="Health check against the configured FastAPI service." action={
            health ? <Badge variant={isHealthy ? "success" : "danger"}>{isHealthy ? "Healthy" : "Unhealthy"}</Badge> : <Badge variant="neutral">Not checked</Badge>
          } />
          <div className="ui-card__body stack">
            <div className="detail-item"><div className="detail-item__label">Configured base URL</div><div className="detail-item__value">{getApiBaseUrl()}</div></div>
            {health && <pre className="api-response">{JSON.stringify(health, null, 2)}</pre>}
            {!health && !healthError && <p className="muted small-text">Select “Check API” to test connectivity. No connection is assumed.</p>}
          </div>
        </Card>

        <Card>
          <CardHeader title="Application information" description="Frontend project details" />
          <div className="bar-list">
            <div className="row" style={{ justifyContent: "space-between" }}><span>Application</span><strong>AI Workplace Safety Monitoring</strong></div>
            <div className="row" style={{ justifyContent: "space-between" }}><span>Frontend</span><span className="muted">React + Vite</span></div>
            <div className="row" style={{ justifyContent: "space-between" }}><span>AI summaries</span><Badge variant="warning">Not configured</Badge></div>
            <div className="row" style={{ justifyContent: "space-between" }}><span>Detection decisions</span><Badge variant="info">YOLO / CV service</Badge></div>
          </div>
        </Card>
      </div>
    </>
  );
}

export default SettingsPage;
