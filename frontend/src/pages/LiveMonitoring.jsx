import VideoProcessingPanel from "../components/monitoring/VideoProcessingPanel";
import PageHeading from "../components/common/PageHeading";
import "../styles/monitoring.css";

function LiveMonitoring() {
  return (
    <div className="live-monitoring-page">
      <PageHeading
        title="Monitoring"
        description="Analyse recorded site videos and check every worker for a hard hat and a vest."
      />
      <VideoProcessingPanel />
    </div>
  );
}

export default LiveMonitoring;
