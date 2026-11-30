import Badge from "../ui/Badge";
import { formatConfidence, formatDate, formatDuration, isHttpUrl } from "../../utils/format";

function IncidentDetails({ incident }) {
  if (!incident) return null;

  const isSuspected = Boolean(incident.incident_id);
  const imageAvailable = isHttpUrl(incident.image_path);

  if (isSuspected) {
    return (
      <div className="stack">
        <div className="ui-alert ui-alert--info">
          Human review required ({incident.human_review_required ? "true" : "false"}). Closing an incident does not confirm a violation.
        </div>
        <div className="detail-grid">
          <div className="detail-item"><div className="detail-item__label">Incident UUID</div><div className="detail-item__value">{incident.incident_id}</div></div>
          <div className="detail-item"><div className="detail-item__label">Session UUID</div><div className="detail-item__value">{incident.session_id}</div></div>
          <div className="detail-item"><div className="detail-item__label">Model</div><div className="detail-item__value">{incident.model_id} v{incident.model_version}</div></div>
          <div className="detail-item"><div className="detail-item__label">Source / Camera</div><div className="detail-item__value">{incident.camera_id || incident.source_video || "—"}</div></div>
          <div className="detail-item"><div className="detail-item__label">Session Track ID</div><div className="detail-item__value">#{incident.worker_track_id} (session-local)</div></div>
          <div className="detail-item">
            <div className="detail-item__label">Violation / Equipment</div>
            <div className="detail-item__value">
              <Badge variant={incident.violation_type === "NO_HELMET" ? "danger" : "warning"}>{incident.violation_type}</Badge>
              {" · "}{incident.equipment_type}
            </div>
          </div>
          <div className="detail-item"><div className="detail-item__label">Lifecycle Status</div><div className="detail-item__value">{incident.lifecycle_status}</div></div>
          <div className="detail-item"><div className="detail-item__label">Human Review Status</div><div className="detail-item__value">{incident.review_status}</div></div>
          <div className="detail-item"><div className="detail-item__label">Confirmed Violation</div><div className="detail-item__value">{incident.confirmed_violation ? "Yes (Human confirmed)" : "No"}</div></div>
          <div className="detail-item"><div className="detail-item__label">Video Timestamps</div><div className="detail-item__value">{incident.opened_at_seconds.toFixed(2)}s → {incident.closed_at_seconds != null ? `${incident.closed_at_seconds.toFixed(2)}s` : "OPEN"}</div></div>
          <div className="detail-item"><div className="detail-item__label">Duration</div><div className="detail-item__value">{incident.duration_seconds != null ? formatDuration(incident.duration_seconds) : "—"}</div></div>
          <div className="detail-item"><div className="detail-item__label">Peak Negative Evidence Ratio</div><div className="detail-item__value">{incident.peak_negative_ratio != null ? `${incident.peak_negative_ratio.toFixed(3)} (temporal ratio, not YOLO confidence)` : "Unavailable"}</div></div>
          <div className="detail-item"><div className="detail-item__label">Negative Observations</div><div className="detail-item__value">{incident.negative_observations}</div></div>
          <div className="detail-item"><div className="detail-item__label">Closure Reason</div><div className="detail-item__value">{incident.closure_reason || "—"}</div></div>
          <div className="detail-item"><div className="detail-item__label">Origin Flags</div><div className="detail-item__value">{incident.is_mock ? "Mock adapter" : "Real pipeline"}{incident.is_synthetic ? " · Synthetic/Test" : ""}</div></div>
          <div className="detail-item"><div className="detail-item__label">Reviewed By / Notes</div><div className="detail-item__value">{incident.reviewed_by ? `${incident.reviewed_by} (${formatDate(incident.reviewed_at)})` : "Pending"}{incident.review_notes ? ` · ${incident.review_notes}` : ""}</div></div>
        </div>
      </div>
    );
  }

  return (
    <div className="stack">
      {imageAvailable ? (
        <img
          src={incident.image_path}
          alt={`Evidence for incident ${incident.id}`}
          style={{ width: "100%", maxHeight: 260, objectFit: "contain", borderRadius: "var(--radius-md)", background: "var(--color-background)" }}
        />
      ) : incident.image_path ? (
        <div className="ui-alert ui-alert--info">
          Evidence path is recorded, but the backend does not expose a documented image URL.
          <strong>{incident.image_path}</strong>
        </div>
      ) : (
        <div className="empty-state" style={{ minHeight: 90 }}>No image evidence is attached to this incident.</div>
      )}
      <div className="detail-grid">
        <div className="detail-item"><div className="detail-item__label">Incident ID</div><div className="detail-item__value">{incident.id}</div></div>
        <div className="detail-item"><div className="detail-item__label">Event ID</div><div className="detail-item__value">{incident.event_id}</div></div>
        <div className="detail-item"><div className="detail-item__label">Camera ID</div><div className="detail-item__value">{incident.camera_id}</div></div>
        <div className="detail-item"><div className="detail-item__label">Worker tracking ID</div><div className="detail-item__value">{incident.worker_track_id ?? "Not recorded"}</div></div>
        <div className="detail-item">
          <div className="detail-item__label">Violation type</div>
          <div className="detail-item__value"><Badge variant={incident.violation_type === "NO_HELMET" ? "danger" : "warning"}>{incident.violation_type}</Badge></div>
        </div>
        <div className="detail-item"><div className="detail-item__label">Confidence</div><div className="detail-item__value">{formatConfidence(incident.confidence)}</div></div>
        <div className="detail-item"><div className="detail-item__label">Duration</div><div className="detail-item__value">{formatDuration(incident.duration_seconds)}</div></div>
        <div className="detail-item"><div className="detail-item__label">Timestamp</div><div className="detail-item__value">{formatDate(incident.timestamp)}</div></div>
      </div>
    </div>
  );
}

export default IncidentDetails;
