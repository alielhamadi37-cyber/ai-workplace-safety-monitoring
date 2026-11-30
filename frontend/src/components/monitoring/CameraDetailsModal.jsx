import Badge from "../ui/Badge";
import Modal from "../ui/Modal";

function CameraDetailsModal({ camera, onClose, demoInventory }) {
  if (!camera) return null;

  const isConnected = camera.status === "connected";

  return (
    <Modal open={Boolean(camera)} onClose={onClose} title="Camera details" size="large">
      <div className="camera-details">
        <div className="camera-details__intro">
          <span className="camera-details__id">{camera.id}</span>
          {demoInventory && <Badge variant="warning">DEMO INVENTORY</Badge>}
        </div>
        <div className="detail-grid">
          <div className="detail-item"><div className="detail-item__label">Camera name</div><div className="detail-item__value">{camera.name}</div></div>
          <div className="detail-item"><div className="detail-item__label">Location</div><div className="detail-item__value">{camera.location || "Not recorded"}</div></div>
          <div className="detail-item"><div className="detail-item__label">Connection status</div><div className="detail-item__value"><Badge variant={isConnected ? "success" : "neutral"}>{isConnected ? "Connected" : "Unverified · no connection endpoint"}</Badge></div></div>
          <div className="detail-item"><div className="detail-item__label">Stream URL</div><div className="detail-item__value">Not configured</div></div>
          <div className="detail-item"><div className="detail-item__label">Last connection</div><div className="detail-item__value">Not reported</div></div>
          <div className="detail-item"><div className="detail-item__label">Detection configuration</div><div className="detail-item__value">YOLO / PPE detection service not connected</div></div>
        </div>
        <p className="camera-details__notice">No stream address or credentials are stored or displayed in this interface.</p>
      </div>
    </Modal>
  );
}

export default CameraDetailsModal;
