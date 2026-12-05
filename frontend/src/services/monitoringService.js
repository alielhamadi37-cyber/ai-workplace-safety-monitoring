import { getIncidents } from "./incidentService.js";

export function getRecentMonitoringEvents() {
  return getIncidents({ limit: 100 });
}

function countFrom(value, fallback = null) {
  if (typeof value === "number" && Number.isFinite(value)) return value;
  if (Array.isArray(value)) return value.length;
  return fallback;
}

function stateCount(distribution, key, legacyValue) {
  if (distribution && typeof distribution === "object" && !Array.isArray(distribution)) {
    return Number.isFinite(distribution[key]) ? distribution[key] : 0;
  }
  return legacyValue ?? null;
}

/** Normalize EXP04's persisted summary and the earlier explicit mock schema. */
export function adaptProcessingMonitoringStats(job, summaryResponse, incidents = [], framesResponse = null) {
  const stats = summaryResponse?.summary_stats || job?.summary_stats || {};
  const frameItems = framesResponse?.items || [];
  const temporal = stats.temporal_state_distribution;
  const legacy = stats;
  const trackIds = stats.distinct_track_ids ?? stats.track_ids;
  let trackCount = null;
  if (Array.isArray(trackIds)) trackCount = new Set(trackIds).size;
  else if (Number.isFinite(trackIds)) trackCount = trackIds;
  else if (frameItems.length) {
    trackCount = new Set(frameItems.map((item) => item.worker_track_id).filter((id) => id != null)).size;
  }

  return {
    processedFrames: countFrom(stats.processed_frames),
    workerObservations: countFrom(stats.worker_observations, framesResponse?.total ?? null),
    sessionTrackCount: trackCount,
    compliantObservations: stateCount(temporal, "COMPLIANT", legacy.compliant_observations),
    unknownObservations: stateCount(temporal, "UNKNOWN", legacy.unknown_observations),
    suspectedViolationObservations: stateCount(temporal, "SUSPECTED_VIOLATION", legacy.suspected_violation_observations),
    suspectedIncidents: countFrom(stats.suspected_incidents, stats.suspected_incidents_count ?? incidents.length),
    confirmedViolations: countFrom(stats.confirmed_violations, stats.confirmed_violations_count ?? incidents.filter((item) => item.confirmed_violation === true).length),
    throughputFps: stats.end_to_end_fps ?? stats.throughput_fps ?? null,
    realTimeFactor: stats.real_time_factor ?? null,
    sourceComplete: stats.source_complete ?? null,
    modelId: stats.model_id || job?.model_id || summaryResponse?.model_id || "EXP04",
    modelVersion: stats.model_version || job?.model_version || summaryResponse?.model_version || "1.0.0",
    sessionStatus: job?.status || summaryResponse?.status || "UNKNOWN",
    isMock: Boolean(job?.is_mock ?? summaryResponse?.is_mock),
    inferenceMode: job?.inference_mode || summaryResponse?.inference_mode || "unavailable",
  };
}
