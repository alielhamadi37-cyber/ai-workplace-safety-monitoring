import { getIncidents } from "./incidentService";

export function getRecentMonitoringEvents() {
  return getIncidents({ limit: 100 });
}
