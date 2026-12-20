import { useState } from "react";
import VideoProcessingPanel from "../components/monitoring/VideoProcessingPanel";
import Alert from "../components/ui/Alert";
import PageHeading from "../components/common/PageHeading";
import { loadCameraInventory } from "../services/cameraService";
import "../styles/monitoring.css";

function readCameras() {
  try {
    return { cameras: loadCameraInventory().cameras, error: "" };
  } catch (error) {
    return { cameras: [], error: error.message || "Saved camera list could not be loaded." };
  }
}

function LiveMonitoring() {
  const [{ cameras, error }] = useState(readCameras);

  return (
    <div className="live-monitoring-page">
      <PageHeading
        title="Monitoring"
        description="Analyse recorded site videos and check every worker for a hard hat and a vest."
      />
      {error && <Alert type="danger" title="Camera list unavailable">{error}</Alert>}
      <VideoProcessingPanel cameras={cameras} />
    </div>
  );
}

export default LiveMonitoring;
