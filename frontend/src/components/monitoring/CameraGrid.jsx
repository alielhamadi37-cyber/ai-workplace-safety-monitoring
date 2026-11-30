import CameraCard from "./CameraCard";

function CameraGrid({
  cameras,
  demoInventory,
  demoMode,
  detectionsByCamera = {},
  workerCounts = {},
  workers = [],
  events = [],
  activeDemoAlertId,
  fullscreenCameraId,
  onOpenDetails,
  onFullscreen,
}) {
  if (cameras.length === 0) {
    return <div className="monitoring-empty">No cameras match the selected filters.</div>;
  }

  return (
    <div className="camera-monitor-grid">
      {cameras.map((camera) => (
        <CameraCard
          key={camera.id}
          camera={camera}
          detections={detectionsByCamera[camera.id] || []}
          demoInventory={demoInventory}
          demoMode={demoMode}
          workerCount={workerCounts[camera.id] || 0}
          workers={workers}
          events={events}
          activeDemoAlertId={activeDemoAlertId}
          fullscreen={camera.id === fullscreenCameraId}
          onOpenDetails={onOpenDetails}
          onFullscreen={onFullscreen}
        />
      ))}
    </div>
  );
}

export default CameraGrid;
