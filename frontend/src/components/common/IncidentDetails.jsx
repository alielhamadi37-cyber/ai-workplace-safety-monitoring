import Badge from "../ui/Badge";
import { formatConfidence, formatDate, formatDuration, isHttpUrl } from "../../utils/format";

function IncidentDetails({ incident }) {
  if (!incident) return null;
  const imageAvailable = isHttpUrl(incident.image_path);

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
