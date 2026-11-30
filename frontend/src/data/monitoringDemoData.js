export const demoCameras = [
  { id: "CAM-01", name: "Main Entrance", location: "Main site entrance", status: "unverified", lastActivity: null, streamConfigured: false },
  { id: "CAM-02", name: "Construction Zone A", location: "Building A · active works", status: "unverified", lastActivity: null, streamConfigured: false },
  { id: "CAM-03", name: "Storage Area", location: "Materials storage", status: "unverified", lastActivity: null, streamConfigured: false },
  { id: "CAM-04", name: "Loading Zone", location: "Loading and delivery area", status: "unverified", lastActivity: null, streamConfigured: false },
];

export const demoMonitoringStats = {
  workersDetected: 25,
  violationsToday: 12,
};

export const demoWorkers = [
  { id: 102, cameraId: "CAM-01", hardhat: "missing", vest: "detected", confidence: 0.96, durationSeconds: 42, violationType: "NO_HELMET" },
  { id: 108, cameraId: "CAM-02", hardhat: "detected", vest: "missing", confidence: 0.91, durationSeconds: 28, violationType: "NO_VEST" },
  { id: 115, cameraId: "CAM-03", hardhat: "detected", vest: "detected", confidence: 0.98, durationSeconds: 65, violationType: null },
  { id: 121, cameraId: "CAM-03", hardhat: "missing", vest: "detected", confidence: 0.98, durationSeconds: 17, violationType: "NO_HELMET" },
];

export const demoDetectionsByCamera = {
  "CAM-01": [
    { id: "cam01-person-102", label: "Person", confidence: 0.96, workerTrackId: 102, status: "violation", box: { x: 32, y: 65, width: 10, height: 25 } },
    { id: "cam01-vest-102", label: "Safety Vest", confidence: 0.93, workerTrackId: 102, status: "compliant", box: { x: 33, y: 76, width: 7, height: 7 } },
  ],
  "CAM-02": [
    { id: "cam02-person-108", label: "Person", confidence: 0.91, workerTrackId: 108, status: "violation", box: { x: 54, y: 65, width: 9, height: 25 } },
    { id: "cam02-hardhat-108", label: "Hardhat", confidence: 0.94, workerTrackId: 108, status: "compliant", box: { x: 55, y: 67, width: 5, height: 5 } },
  ],
  "CAM-03": [
    { id: "cam03-person-115", label: "Person", confidence: 0.98, workerTrackId: 115, status: "compliant", box: { x: 76, y: 65, width: 9, height: 25 } },
    { id: "cam03-vest-115", label: "Safety Vest", confidence: 0.95, workerTrackId: 115, status: "compliant", box: { x: 77, y: 75, width: 5, height: 8 } },
    { id: "cam03-person-121", label: "Person", confidence: 0.98, workerTrackId: 121, status: "violation", box: { x: 32, y: 65, width: 10, height: 25 } },
  ],
  "CAM-04": [
    { id: "cam04-person-uncertain", label: "Person candidate", confidence: 0.54, workerTrackId: null, status: "uncertain", box: { x: 53, y: 65, width: 10, height: 25 } },
  ],
};

export const demoSafetyEvents = [
  { id: "EVT-001", workerId: 102, cameraId: "CAM-01", violationType: "NO_HELMET", timestamp: "10:42:15", confidence: 0.96 },
  { id: "EVT-002", workerId: 108, cameraId: "CAM-02", violationType: "NO_VEST", timestamp: "10:40:32", confidence: 0.91 },
  { id: "EVT-003", workerId: 121, cameraId: "CAM-03", violationType: "NO_HELMET", timestamp: "10:38:21", confidence: 0.98 },
];
