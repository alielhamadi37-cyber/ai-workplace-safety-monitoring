import { useEffect, useRef, useState } from "react";
import { getSuspectedIncidents } from "../services/incidentService";
import { useToast } from "./useToast";

const POLL_MS = 10000;
const LABELS = { NO_HELMET: "no helmet", NO_VEST: "no vest" };

// Polls real (non-synthetic) incidents waiting for human review.
// The first poll only records what already exists; later polls toast new ones.
export function usePendingIncidentAlerts() {
  const notify = useToast();
  const [pendingCount, setPendingCount] = useState(0);
  const knownIds = useRef(null);

  useEffect(() => {
    let active = true;

    async function poll() {
      try {
        const incidents = await getSuspectedIncidents({
          reviewStatus: "PENDING_REVIEW",
          includeSynthetic: false,
          limit: 200,
        });
        if (!active || !Array.isArray(incidents)) return;
        setPendingCount(incidents.length);
        const ids = new Set(incidents.map((incident) => incident.incident_id));
        if (knownIds.current) {
          const fresh = incidents.filter((incident) => !knownIds.current.has(incident.incident_id));
          fresh.slice(0, 3).forEach((incident) => {
            const label = LABELS[incident.violation_type] || incident.violation_type;
            notify(
              `New suspected incident: ${label} · ${incident.camera_id || "unknown camera"} · ${Number(incident.opened_at_seconds || 0).toFixed(1)}s. Human review required.`,
              "warning",
            );
          });
          if (fresh.length > 3) notify(`${fresh.length - 3} more new suspected incidents to review.`, "warning");
        }
        knownIds.current = ids;
      } catch {
        // Backend offline: keep the last known count, try again next poll.
      }
    }

    poll();
    const timer = window.setInterval(poll, POLL_MS);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, [notify]);

  return pendingCount;
}
