import { useEffect, useState } from "react";
import PageHeading from "../components/common/PageHeading";
import Icon from "../components/common/Icon";
import Alert from "../components/ui/Alert";
import Badge from "../components/ui/Badge";
import Button from "../components/ui/Button";
import Card, { CardHeader } from "../components/ui/Card";
import { useToast } from "../hooks/useToast";
import { getApiBaseUrl } from "../services/api";
import { getApiHealth } from "../services/dashboardService";
import { getModelHealth, getModelInfo } from "../services/modelService";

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
  const [modelHealth, setModelHealth] = useState(null);
  const [modelInfo, setModelInfo] = useState(null);
  const [healthError, setHealthError] = useState("");
  const [checking, setChecking] = useState(false);

  useEffect(() => {
    document.documentElement.dataset.density = preferences.compactDensity ? "compact" : "comfortable";
  }, [preferences.compactDensity]);

  async function checkConnection() {
    setChecking(true);
    setHealthError("");
    try {
      const [apiHealthRes, modelHealthRes, modelInfoRes] = await Promise.all([
        getApiHealth(),
        getModelHealth(),
        getModelInfo(),
      ]);
      setHealth(apiHealthRes);
      setModelHealth(modelHealthRes);
      setModelInfo(modelInfoRes);
    } catch (error) {
      setHealth(null);
      setModelHealth(null);
      setModelInfo(null);
      setHealthError(error.message || "Could not connect to API health endpoint.");
    } finally {
      setChecking(false);
    }
  }

  useEffect(() => {
    let active = true;
    Promise.all([getApiHealth(), getModelHealth(), getModelInfo()])
      .then(([apiHealthRes, modelHealthRes, modelInfoRes]) => {
        if (!active) return;
        setHealth(apiHealthRes);
        setModelHealth(modelHealthRes);
        setModelInfo(modelInfoRes);
        setHealthError("");
      })
      .catch((error) => {
        if (!active) return;
        setHealth(null);
        setModelHealth(null);
        setModelInfo(null);
        setHealthError(error.message || "Could not connect to API health endpoint.");
      });
    return () => { active = false; };
  }, []);

  function updatePreference(key) {
    const next = { ...preferences, [key]: !preferences[key] };
    try {
      window.localStorage.setItem(preferencesKey, JSON.stringify(next));
      setPreferenceState({ preferences: next, error: "" });
      setPreferenceError("");
      notify("Browser display preference updated.", "success");
    } catch (error) {
      setPreferenceError(`Could not save preferences in this browser: ${error.message}`);
    }
  }

  return (
    <>
      <PageHeading
        title="Settings"
        description="Model status, backend connection and display preferences."
      />

      {preferenceError && <Alert type="danger" title="Browser storage error">{preferenceError}</Alert>}

      <div className="content-grid grid-2 section-spacer">
        <Card>
          <CardHeader
            title="Detection model"
            description="YOLO11n · EXP04"
            action={
              modelHealth && (
                <Badge variant={modelHealth.real_inference_available ? "success" : "warning"}>
                  {modelHealth.real_inference_available ? "Ready" : "Loads on next video"}
                </Badge>
              )
            }
          />
          <div className="ui-card__body stack">
            {modelHealth && modelInfo ? (
              <div className="detail-grid">
                <div className="detail-item"><div className="detail-item__label">AI package</div><div className="detail-item__value">{modelInfo.package_installed ? "Yes (computer_vision_v1.0.0)" : "No"}</div></div>
                <div className="detail-item"><div className="detail-item__label">Model weights</div><div className="detail-item__value">{modelInfo.checkpoint_available ? "Yes (EXP04 .pt)" : "No"}</div></div>
                <div className="detail-item"><div className="detail-item__label">Inference enabled</div><div className="detail-item__value">{modelInfo.inference_enabled ? "Yes" : "No"}</div></div>
                <div className="detail-item"><div className="detail-item__label">Model loaded</div><div className="detail-item__value">{modelHealth.worker_initialized ? "Yes" : "Not yet (starts with the first video)"}</div></div>
                <div className="detail-item"><div className="detail-item__label">Device (configured / active)</div><div className="detail-item__value">{modelInfo.device_configured} / {modelHealth.device_active || "None"}</div></div>
                <div className="detail-item"><div className="detail-item__label">Ready to analyse</div><div className="detail-item__value">{modelInfo.real_inference_available ? "Yes" : "No"}</div></div>
                <div className="detail-item"><div className="detail-item__label">Human review</div><div className="detail-item__value">{modelInfo.safety_policy.human_review_required ? "Required for every incident" : "Optional"}</div></div>
                <div className="detail-item"><div className="detail-item__label">Test accuracy</div><div className="detail-item__value">Precision {modelInfo.evaluation_metrics.precision} · Recall {modelInfo.evaluation_metrics.recall} · mAP50 {modelInfo.evaluation_metrics.map50}</div></div>
              </div>
            ) : (
              <div className="muted small-text">{healthError ? "Backend model endpoints unreachable." : "Loading model readiness…"}</div>
            )}
          </div>
        </Card>

        <Card>
          <CardHeader
            title="Backend"
            description="API and database connection"
            action={<Button variant="secondary" size="small" onClick={checkConnection} loading={checking}><Icon name="refresh" size={14} /> Check connection</Button>}
          />
          <div className="ui-card__body stack">
            <div className="row" style={{ justifyContent: "space-between" }}>
              <span className="muted">API address</span>
              <code>{getApiBaseUrl()}</code>
            </div>
            {health && (
              <div className="row" style={{ justifyContent: "space-between" }}>
                <span className="muted">API & Database</span>
                <Badge variant={health.status === "healthy" ? "success" : "danger"}>
                  {health.status === "healthy" ? "Connected" : `Problem · database ${health.database}`}
                </Badge>
              </div>
            )}
            {healthError && <Alert type="danger" title="Connection failed">{healthError}</Alert>}
            <Alert type="info" title="Alerts">
              Telegram alerts are sent as a suspected incident to review. A violation is only confirmed by a person.
            </Alert>
          </div>
        </Card>
      </div>

      <Card className="section-spacer">
        <CardHeader title="Display" description="Saved in this browser." />
        <div className="ui-card__body stack">
          <PreferenceToggle
            title="Show incident alert banners"
            description="Display browser notifications for review reminders in this session."
            checked={preferences.incidentAlerts}
            onChange={() => updatePreference("incidentAlerts")}
          />
          <PreferenceToggle
            title="Compact table density"
            description="Reduce vertical spacing in incident and observation tables."
            checked={preferences.compactDensity}
            onChange={() => updatePreference("compactDensity")}
          />
        </div>
      </Card>
    </>
  );
}

export default SettingsPage;
