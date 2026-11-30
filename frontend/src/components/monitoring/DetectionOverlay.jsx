const statusClass = {
  compliant: "detection-box--compliant",
  violation: "detection-box--violation",
  uncertain: "detection-box--uncertain",
};

function DetectionOverlay({ detections = [] }) {
  return (
    <div className="detection-overlay" aria-label="Detection overlay">
      {detections.map((detection) => (
        <div
          className={`detection-box ${statusClass[detection.status] || statusClass.uncertain}`}
          key={detection.id}
          style={{
            left: `${detection.box.x}%`,
            top: `${detection.box.y}%`,
            width: `${detection.box.width}%`,
            height: `${detection.box.height}%`,
          }}
        >
          <span className="detection-box__label">
            {detection.label}
            {detection.confidence != null && ` · ${Math.round(detection.confidence * 100)}%`}
            {detection.workerTrackId != null && ` · Worker #${detection.workerTrackId}`}
          </span>
        </div>
      ))}
    </div>
  );
}

export default DetectionOverlay;
