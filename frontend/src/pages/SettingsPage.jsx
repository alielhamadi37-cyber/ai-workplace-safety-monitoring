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
        eyebrow="Workspace & AI readiness"
        title="Settings"
        description="Inspect backend connectivity, EXP04 AI package readiness, safety restrictions, and browser preferences."
      />

      {preferenceError && <Alert type="danger" title="Browser storage error">{preferenceError}</Alert>}

      <div className="content-grid grid-2 section-spacer">
        <Card>
          <CardHeader
            title="AI Model & Package Readiness"
            description="Live readiness reported by /model/info and /model/health"
            action={
              modelHealth && (
                <Badge variant={modelHealth.real_inference_available ? "success" : "warning"}>
                  {modelHealth.real_inference_available ? "Real inference ready" : modelHealth.status}
                </Badge>
              )
            }
          />
          <div className="ui-card__body stack">
            {modelHealth && modelInfo ? (
              <div className="detail-grid">
                <div className="detail-item"><div className="detail-item__label">AI Package Installed</div><div className="detail-item__value">{modelInfo.package_installed ? "Yes (computer_vision_v1.0.0)" : "No"}</div></div>
                <div className="detail-item"><div className="detail-item__label">Checkpoint Available</div><div className="detail-item__value">{modelInfo.checkpoint_available ? "Yes (EXP04 .pt)" : "No"}</div></div>
                <div className="detail-item"><div className="detail-item__label">Inference Enabled</div><div className="detail-item__value">{modelInfo.inference_enabled ? "Yes" : "No"}</div></div>
                <div className="detail-item"><div className="detail-item__label">Worker Initialized</div><div className="detail-item__value">{modelHealth.worker_initialized ? "Yes" : "No (lazy / unavailable)"}</div></div>
                <div className="detail-item"><div className="detail-item__label">Device (Configured / Active)</div><div className="detail-item__value">{modelInfo.device_configured} / {modelHealth.device_active || "None"}</div></div>
                <div className="detail-item"><div className="detail-item__label">Real Inference Available</div><div className="detail-item__value">{modelInfo.real_inference_available ? "Yes" : "No (Demo / Mock only)"}</div></div>
                <div className="detail-item"><div className="detail-item__label">Prototype Safety Policy</div><div className="detail-item__value">production_approved={String(modelInfo.safety_policy.production_approved)} · human_review_required={String(modelInfo.safety_policy.human_review_required)} · automatic_alerts={String(modelInfo.safety_policy.automatic_alerts)}</div></div>
                <div className="detail-item"><div className="detail-item__label">EXP04 Evaluation Metrics</div><div className="detail-item__value">P={modelInfo.evaluation_metrics.precision} · R={modelInfo.evaluation_metrics.recall} · mAP50={modelInfo.evaluation_metrics.map50}</div></div>
              </div>
            ) : (
              <div className="muted small-text">{healthError ? "Backend model endpoints unreachable." : "Loading model readiness…"}</div>
            )}
          </div>
        </Card>

        <Card>
          <CardHeader
            title="Backend API & Database Health"
            description="Verifies /health and PostgreSQL connectivity"
            action={<Button variant="secondary" size="small" onClick={checkConnection} loading={checking}><Icon name="refresh" size={14} /> Check connection</Button>}
          />
          <div className="ui-card__body stack">
            <div className="row" style={{ justifyContent: "space-between" }}>
              <span className="muted">Configured API base URL</span>
              <code>{getApiBaseUrl()}</code>
            </div>
            {health && (
              <div className="row" style={{ justifyContent: "space-between" }}>
                <span className="muted">API & Database</span>
                <Badge variant={health.status === "healthy" ? "success" : "danger"}>
                  {health.status} · DB {health.database}
                </Badge>
              </div>
            )}
            {healthError && <Alert type="danger" title="Connection failed">{healthError}</Alert>}
            <Alert type="info" title="Notification & confirmation restrictions">
              Automatic Telegram, email, and webhook alerts are disabled (`automatic_alerts = false`). Violations cannot be auto-confirmed without human review.
            </Alert>
          </div>
        </Card>
      </div>

      <Card className="section-spacer">
        <CardHeader title="Browser display preferences" description="Stored in this browser's localStorage only." />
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
