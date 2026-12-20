import Badge from "../ui/Badge";
import Button from "../ui/Button";
import { useState } from "react";
import { getApiUrl } from "../../services/api";
import { formatDate, formatDuration } from "../../utils/format";
import { humanize } from "../../utils/labels";

function IncidentEvidence({ incident }) {
  const refs = incident.evidence_references || {};
  const [view, setView] = useState("annotated");
  const imageRef = view === "annotated" ? refs.annotated_image_url : refs.original_image_url;
  const startAt = Math.max(0, Number(incident.opened_at_seconds || 0) - 1);

  if (!refs.annotated_image_url && !refs.original_image_url && !refs.annotated_video_url) {
    return (
      <div className="empty-state" style={{ minHeight: 90 }}>
        No evidence image is attached to this incident.
      </div>
    );
  }

  return (
    <div className="stack">
      {(refs.annotated_image_url || refs.original_image_url) && (
        <div className="stack" style={{ gap: 8 }}>
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: 8 }}>
            <strong>Evidence frame{refs.evidence_timestamp_seconds != null ? ` · ${Number(refs.evidence_timestamp_seconds).toFixed(1)}s` : ""}</strong>
            {refs.annotated_image_url && refs.original_image_url && (
              <div style={{ display: "flex", gap: 6 }}>
                <Button size="small" variant={view === "annotated" ? "primary" : "secondary"} onClick={() => setView("annotated")}>Annotated</Button>
                <Button size="small" variant={view === "original" ? "primary" : "secondary"} onClick={() => setView("original")}>Original</Button>
              </div>
            )}
          </div>
          {imageRef && (
            <a href={getApiUrl(imageRef)} target="_blank" rel="noreferrer">
              <img
                src={getApiUrl(imageRef)}
                alt={`${view} evidence frame for incident ${incident.incident_id}`}
                style={{ width: "100%", maxHeight: 320, objectFit: "contain", borderRadius: "var(--radius-md)", background: "var(--color-background)" }}
              />
            </a>
          )}
        </div>
      )}
      {refs.annotated_video_url && (
        <div className="stack" style={{ gap: 8 }}>
          <strong>Annotated video from {startAt.toFixed(1)}s</strong>
          <video
            controls
            preload="metadata"
            src={`${getApiUrl(refs.annotated_video_url)}#t=${startAt}`}
            style={{ width: "100%", maxHeight: 320, borderRadius: "var(--radius-md)", background: "#000" }}
          />
        </div>
      )}
    </div>
  );
}

function Detail({ label, children }) {
  return (
    <div className="detail-item">
      <div className="detail-item__label">{label}</div>
      <div className="detail-item__value">{children}</div>
    </div>
  );
}

function IncidentDetails({ incident }) {
  if (!incident) return null;

  return (
    <div className="stack">
      <IncidentEvidence incident={incident} />
      <div className="detail-grid">
        <Detail label="Violation">
          <Badge variant={incident.violation_type === "NO_HELMET" ? "danger" : "warning"}>{humanize(incident.violation_type)}</Badge>
        </Detail>
        <Detail label="Review status">{humanize(incident.review_status)}</Detail>
        <Detail label="Camera">{incident.camera_id || incident.source_video || "—"}</Detail>
        <Detail label="Worker">#{incident.worker_track_id} (tracked in this video)</Detail>
        <Detail label="In video">
          {incident.opened_at_seconds.toFixed(1)}s → {incident.closed_at_seconds != null ? `${incident.closed_at_seconds.toFixed(1)}s` : "still open"}
          {incident.duration_seconds != null ? ` · ${formatDuration(incident.duration_seconds)}` : ""}
        </Detail>
        <Detail label="Evidence ratio">
          {incident.peak_negative_ratio != null ? `${incident.peak_negative_ratio.toFixed(2)} · ${incident.negative_observations} negative observations` : "—"}
        </Detail>
        <Detail label="Model">{incident.model_id} v{incident.model_version}</Detail>
        <Detail label="Detected">{formatDate(incident.created_at)}</Detail>
        <Detail label="Reviewed by">
          {incident.reviewed_by ? `${incident.reviewed_by} · ${formatDate(incident.reviewed_at)}` : "Not reviewed yet"}
          {incident.review_notes ? ` · ${incident.review_notes}` : ""}
        </Detail>
        <Detail label="Incident ID"><span className="mono">{incident.incident_id}</span></Detail>
      </div>
    </div>
  );
}

export default IncidentDetails;
