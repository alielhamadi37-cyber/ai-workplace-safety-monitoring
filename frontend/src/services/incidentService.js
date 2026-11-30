import { apiRequest } from "./api.js";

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

export function getSuspectedIncidents({
  sessionId,
  cameraId,
  lifecycleStatus,
  reviewStatus,
  violationType,
  includeSynthetic = true,
  skip = 0,
  limit = 100,
} = {}) {
  const params = new URLSearchParams({
    include_synthetic: String(Boolean(includeSynthetic)),
    skip: String(skip),
    limit: String(limit),
  });
  if (sessionId) params.set("session_id", sessionId);
  if (cameraId) params.set("camera_id", cameraId);
  if (lifecycleStatus) params.set("lifecycle_status", lifecycleStatus);
  if (reviewStatus) params.set("review_status", reviewStatus);
  if (violationType) params.set("violation_type", violationType);
  return apiRequest(`/suspected-incidents?${params.toString()}`);
}

export function getSuspectedIncident(incidentId) {
  return apiRequest(`/suspected-incidents/${encodeURIComponent(incidentId)}`);
}

export function reviewSuspectedIncident(incidentId, { decision, reviewedBy, reviewNotes }) {
  return apiRequest(`/suspected-incidents/${encodeURIComponent(incidentId)}/review`, {
    method: "POST",
    body: JSON.stringify({
      decision,
      reviewed_by: reviewedBy || "safety_reviewer",
      review_notes: reviewNotes || null,
    }),
  });
}
