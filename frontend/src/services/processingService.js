import { apiRequest } from "./api";

export function createProcessingJob({
  file,
  cameraId,
  processingFps = 5,
  saveVideo = true,
  inferenceMode = "auto",
}) {
  const formData = new FormData();
  formData.append("file", file);
  if (cameraId) formData.append("camera_id", cameraId);
  if (processingFps != null) formData.append("processing_fps", String(processingFps));
  formData.append("save_video", String(Boolean(saveVideo)));
  formData.append("inference_mode", inferenceMode);

  return apiRequest("/processing/jobs", {
    method: "POST",
    body: formData,
  });
}

export function listProcessingJobs({ status, cameraId, skip = 0, limit = 25 } = {}) {
  const params = new URLSearchParams({ skip: String(skip), limit: String(limit) });
  if (status) params.set("status", status);
  if (cameraId) params.set("camera_id", cameraId);
  return apiRequest(`/processing/jobs?${params.toString()}`);
}

export function getProcessingJob(jobId) {
  return apiRequest(`/processing/jobs/${encodeURIComponent(jobId)}`);
}

export function getProcessingJobSummary(jobId) {
  return apiRequest(`/processing/jobs/${encodeURIComponent(jobId)}/summary`);
}

export function getProcessingJobEvents(jobId, { skip = 0, limit = 100 } = {}) {
  const params = new URLSearchParams({ skip: String(skip), limit: String(limit) });
  return apiRequest(`/processing/jobs/${encodeURIComponent(jobId)}/events?${params.toString()}`);
}

export function getProcessingJobIncidents(jobId, { skip = 0, limit = 100 } = {}) {
  const params = new URLSearchParams({ skip: String(skip), limit: String(limit) });
  return apiRequest(`/processing/jobs/${encodeURIComponent(jobId)}/incidents?${params.toString()}`);
}

export function getProcessingJobFrames(jobId, { workerState, trackId, skip = 0, limit = 25 } = {}) {
  const params = new URLSearchParams({ skip: String(skip), limit: String(limit) });
  if (workerState) params.set("worker_state", workerState);
  if (trackId != null && trackId !== "") params.set("track_id", String(trackId));
  return apiRequest(`/processing/jobs/${encodeURIComponent(jobId)}/frames?${params.toString()}`);
}
