import { apiRequest } from "./api";

export function getIncidents({ cameraId, violationType, skip = 0, limit = 100 } = {}) {
  const params = new URLSearchParams({ skip: String(skip), limit: String(limit) });
  if (cameraId) params.set("camera_id", cameraId);
  if (violationType) params.set("violation_type", violationType);
  return apiRequest(`/incidents/?${params.toString()}`);
}

export function getIncidentStats() {
  return apiRequest("/incidents/stats");
}

export function deleteIncident(incidentId) {
  return apiRequest(`/incidents/${encodeURIComponent(incidentId)}`, { method: "DELETE" });
}

export function createIncident(incident) {
  return apiRequest("/incidents/", {
    method: "POST",
    body: JSON.stringify(incident),
  });
}
