import { getIncidents } from "./incidentService.js";

export function getRecentMonitoringEvents() {
  return getIncidents({ limit: 100 });
}

/**
 * Normalize backend processing job summary + incidents + frames without
 * inventing missing metrics or conflating UNKNOWN observations with COMPLIANT.
 */
export function adaptProcessingMonitoringStats(job, summaryResponse, incidents = [], framesResponse = null) {
  const stats = summaryResponse?.summary_stats || job?.summary_stats || {};
  const frameItems = framesResponse?.items || [];

  const trackSet = new Set();
  if (Array.isArray(stats.track_ids)) {
    stats.track_ids.forEach((id) => trackSet.add(id));
  } else {
    frameItems.forEach((item) => {
      if (item.worker_track_id != null) trackSet.add(item.worker_track_id);
    });
  }

  const compliantObs = stats.compliant_observations ?? null;
  const unknownObs = stats.unknown_observations ?? null;
  const violationObs = stats.suspected_violation_observations ?? null;

  return {
    processedFrames: stats.processed_frames ?? null,
    workerObservations: stats.worker_observations ?? framesResponse?.total ?? null,
    sessionTrackCount: trackSet.size > 0 ? trackSet.size : null,
    compliantObservations: compliantObs,
    unknownObservations: unknownObs,
    suspectedViolationObservations: violationObs,
    suspectedIncidents: stats.suspected_incidents_count ?? incidents.length,
    confirmedViolations:
      stats.confirmed_violations_count ??
      incidents.filter((item) => item.confirmed_violation === true).length,
    throughputFps: stats.throughput_fps ?? job?.processing_fps ?? null,
    modelId: job?.model_id || summaryResponse?.model_id || "EXP04",
    modelVersion: job?.model_version || summaryResponse?.model_version || "1.0.0",
    sessionStatus: job?.status || summaryResponse?.status || "UNKNOWN",
    isMock: Boolean(job?.is_mock ?? summaryResponse?.is_mock),
    inferenceMode: job?.inference_mode || summaryResponse?.inference_mode || "unavailable",
  };
}
