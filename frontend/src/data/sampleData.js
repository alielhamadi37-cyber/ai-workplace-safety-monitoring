function minutesAgo(minutes) {
  return new Date(Date.now() - minutes * 60_000).toISOString();
}

export const sampleIncidents = [
  { id: 1042, event_id: "DEMO-EVT-1042", camera_id: "CAM-02", worker_track_id: 18, violation_type: "NO_HELMET", confidence: 0.94, duration_seconds: 4.8, timestamp: minutesAgo(18), image_path: null },
  { id: 1041, event_id: "DEMO-EVT-1041", camera_id: "CAM-01", worker_track_id: 7, violation_type: "NO_VEST", confidence: 0.89, duration_seconds: 3.2, timestamp: minutesAgo(74), image_path: null },
  { id: 1040, event_id: "DEMO-EVT-1040", camera_id: "CAM-03", worker_track_id: 12, violation_type: "NO_HELMET", confidence: 0.91, duration_seconds: 6.1, timestamp: minutesAgo(145), image_path: null },
  { id: 1039, event_id: "DEMO-EVT-1039", camera_id: "CAM-02", worker_track_id: 22, violation_type: "NO_VEST", confidence: 0.86, duration_seconds: 2.7, timestamp: minutesAgo(370), image_path: null },
  { id: 1038, event_id: "DEMO-EVT-1038", camera_id: "CAM-01", worker_track_id: null, violation_type: "NO_HELMET", confidence: 0.92, duration_seconds: 5.4, timestamp: minutesAgo(810), image_path: null },
  { id: 1037, event_id: "DEMO-EVT-1037", camera_id: "CAM-03", worker_track_id: 4, violation_type: "NO_VEST", confidence: 0.88, duration_seconds: 3.9, timestamp: minutesAgo(1_560), image_path: null },
  { id: 1036, event_id: "DEMO-EVT-1036", camera_id: "CAM-02", worker_track_id: 16, violation_type: "NO_HELMET", confidence: 0.90, duration_seconds: 4.2, timestamp: minutesAgo(2_900), image_path: null },
  { id: 1035, event_id: "DEMO-EVT-1035", camera_id: "CAM-01", worker_track_id: 8, violation_type: "NO_VEST", confidence: 0.87, duration_seconds: 2.9, timestamp: minutesAgo(4_000), image_path: null },
  { id: 1034, event_id: "DEMO-EVT-1034", camera_id: "CAM-03", worker_track_id: 12, violation_type: "NO_HELMET", confidence: 0.93, duration_seconds: 5.7, timestamp: minutesAgo(5_500), image_path: null },
  { id: 1033, event_id: "DEMO-EVT-1033", camera_id: "CAM-02", worker_track_id: 21, violation_type: "NO_VEST", confidence: 0.85, duration_seconds: 3.5, timestamp: minutesAgo(6_900), image_path: null },
  { id: 1032, event_id: "DEMO-EVT-1032", camera_id: "CAM-01", worker_track_id: 6, violation_type: "NO_HELMET", confidence: 0.91, duration_seconds: 4.1, timestamp: minutesAgo(8_200), image_path: null },
  { id: 1031, event_id: "DEMO-EVT-1031", camera_id: "CAM-03", worker_track_id: 11, violation_type: "NO_VEST", confidence: 0.89, duration_seconds: 3.1, timestamp: minutesAgo(10_100), image_path: null },
];

export function getSampleDashboardData() {
  const noHelmet = sampleIncidents.filter((incident) => incident.violation_type === "NO_HELMET").length;
  const noVest = sampleIncidents.length - noHelmet;
  return {
    source: "sample",
    stats: {
      total_incidents: 128,
      no_helmet: 73,
      no_vest: 55,
      incidents_by_camera: { "CAM-01": 41, "CAM-02": 52, "CAM-03": 35 },
    },
    incidents: sampleIncidents,
    sampleCounts: { total: 128, noHelmet, noVest, activeCameras: 3 },
  };
}

export function getSampleIncidents() {
  return sampleIncidents.map((incident) => ({ ...incident }));
}
