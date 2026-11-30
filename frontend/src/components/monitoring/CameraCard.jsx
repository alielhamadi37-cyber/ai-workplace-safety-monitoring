import Badge from "../ui/Badge";
import Icon from "../common/Icon";
import VideoPlayer from "./VideoPlayer";

function CameraCard({ camera, detections, demoInventory, demoMode, workerCount, workers = [], events = [], activeDemoAlertId, fullscreen, onOpenDetails, onFullscreen }) {
  const isConnected = camera.connectionVerified === true && camera.status === "connected";
  const cameraDemoWorkers = demoMode ? workers.filter((worker) => worker.cameraId === camera.id) : [];
  const alertEvent = demoMode
    ? events.find((event) => event.id === activeDemoAlertId && event.cameraId === camera.id)
    : null;
  const alertWorker = alertEvent
    ? cameraDemoWorkers.find((worker) => worker.id === alertEvent.workerId && worker.violationType)
    : null;
  const alertDetections = alertWorker
    ? detections.filter((detection) => detection.workerTrackId === alertWorker.id)
    : [];

  return (
    <article
      className="camera-monitor-card"
      tabIndex={0}
      role="group"
      aria-label={`View details for ${camera.name}, ${camera.id}`}
      onClick={() => onOpenDetails(camera)}
      onKeyDown={(event) => {
        if (event.target !== event.currentTarget) return;
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          onOpenDetails(camera);
        }
      }}
    >
      <header className="camera-monitor-card__header">
        <div className="camera-monitor-card__identity">
          <span className="camera-monitor-card__icon"><Icon name="cameras" size={17} /></span>
          <div className="camera-monitor-card__names">
            <span className="camera-monitor-card__title">{camera.name}</span>
            <span className="camera-monitor-card__id">{camera.id}{demoInventory ? " · DEMO CAMERA" : ""}</span>
          </div>
        </div>
        <Badge variant={isConnected ? "success" : "neutral"}>
          <span className={`badge-dot ${isConnected ? "badge-dot--connected" : ""}`} />
          {isConnected ? "Connected" : "Unverified"}
        </Badge>
      </header>

      <VideoPlayer
        camera={camera}
        detections={alertDetections}
        demoMode={demoMode}
        demoAlert={alertWorker ? { worker: alertWorker, event: alertEvent } : null}
        fullscreen={fullscreen}
        onFullscreen={() => onFullscreen(camera)}
      />

      <footer className="camera-monitor-card__footer">
        <div className="camera-monitor-card__metric">
          <Icon name="worker" size={14} />
          <span>{demoMode ? `${workerCount} demo records` : "Worker detections unavailable"}</span>
        </div>
        <span className="camera-monitor-card__update">
          {camera.lastActivity ? "Update recorded" : "Update not reported"}
        </span>
        <div className="camera-monitor-card__actions">
          <button
            type="button"
            className="icon-button"
            title="View camera details"
            aria-label={`Camera settings: ${camera.id}`}
            onClick={(event) => {
              event.stopPropagation();
              onOpenDetails(camera);
            }}
          >
            <Icon name="settings" size={15} />
          </button>
          <button
            type="button"
            className="icon-button"
            title="Fullscreen"
            aria-label={`Fullscreen: ${camera.id}`}
            onClick={(event) => {
              event.stopPropagation();
              onFullscreen(camera, event);
            }}
          >
            <Icon name="expand" size={15} />
          </button>
        </div>
      </footer>
    </article>
  );
}

export default CameraCard;
