import { apiRequest } from "./api";
import { getIncidentStats, getIncidents } from "./incidentService";

export function getDashboardData() {
  return Promise.all([
    getIncidentStats(),
    getIncidents({ limit: 100 }),
  ]).then(([stats, incidents]) => ({ stats, incidents }));
}

export function getApiHealth() {
  return apiRequest("/health");
}
