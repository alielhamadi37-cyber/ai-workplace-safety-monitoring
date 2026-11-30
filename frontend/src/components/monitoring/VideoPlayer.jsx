import { useState } from "react";
import demoVideo from "../../../../test_videos/chantier.mp4";
import Icon from "../common/Icon";
import DetectionOverlay from "./DetectionOverlay";

function VideoPlayer({ camera, detections = [], demoMode, demoAlert, onFullscreen, fullscreen = false }) {
  const [videoUnavailable, setVideoUnavailable] = useState(false);
  const alertWorker = demoAlert?.worker;
  const violationLabel = alertWorker?.violationType === "NO_HELMET"
    ? "Missing hardhat"
    : alertWorker?.violationType === "NO_VEST"
      ? "Missing safety vest"
      : "";

  return (
    <div className={`live-video ${fullscreen ? "live-video--fullscreen" : ""}`}>
      <div className={`live-video__frame ${demoMode ? "live-video__frame--demo" : ""}`} id={`camera-feed-${camera?.id || "unselected"}`}>
        {demoMode ? (
          <>
            {videoUnavailable ? (
              <img className={`live-video__scene live-video__scene--${camera?.id?.toLowerCase()}`} src="/demo-construction-site.svg" alt="Illustrative construction-site demo image; video unavailable" />
            ) : (
              <video
                className={`live-video__scene live-video__scene--${camera?.id?.toLowerCase()}`}
                src={demoVideo}
                autoPlay
                muted
                loop
                playsInline
                preload="metadata"
                aria-label="Prerecorded construction site demo video, not a live camera stream"
                onError={() => setVideoUnavailable(true)}
              />
            )}
            <div className="live-video__scene-vignette" aria-hidden="true" />
            <DetectionOverlay detections={detections} />
            <div className="live-video__demo-stamp">{videoUnavailable ? "DEMO IMAGE · VIDEO UNAVAILABLE" : "DEMO VIDEO · PRERECORDED CLIP"}</div>
            {alertWorker && (
              <section className="live-video__alert" role="status" aria-label="Simulated safety alert">
                <img
                  className="live-video__alert-avatar"
                  src="/demo-worker-profile.svg"
                  alt="Illustrative demo worker portrait, not a real person"
                />
                <div className="live-video__alert-content">
                  <div className="live-video__alert-heading">
                    <span>DEMO SAFETY ALERT</span>
                    <strong>{violationLabel}</strong>
                  </div>
                  <div className="live-video__alert-worker">
                    Worker #{alertWorker.id}
                    <span>{camera.id} · {demoAlert.event?.id || "DEMO EVENT"}</span>
                  </div>
                  <div className="live-video__alert-details">
                    <span>Confidence <strong>{Math.round(alertWorker.confidence * 100)}%</strong></span>
                    <span>Hardhat <strong>{alertWorker.hardhat}</strong></span>
                    <span>Vest <strong>{alertWorker.vest}</strong></span>
                    {demoAlert.event?.timestamp && <span>Time <strong>{demoAlert.event.timestamp}</strong></span>}
                  </div>
                </div>
              </section>
            )}
          </>
        ) : (
          <div className="live-video__offline">
            <span className="live-video__offline-icon"><Icon name="monitoring" size={25} /></span>
            <strong>Live video stream not configured</strong>
            <span>{camera?.id || "Camera"} · Stream unavailable</span>
          </div>
        )}
        <div className="live-video__topline">
          <span className="live-video__camera-tag">
            <span className={`live-video__status-dot ${demoMode ? "live-video__status-dot--demo" : ""}`} />
            {demoMode ? "DEMO FEED" : "NO SIGNAL"}
          </span>
          <span className="live-video__resolution">{demoMode ? "SIMULATED FEED" : "LIVE FEED UNAVAILABLE"}</span>
        </div>
        <div className="live-video__controls">
          <span><Icon name="clock" size={13} /> {camera?.lastActivity ? "Last camera update recorded" : "Camera timestamp unavailable"}</span>
          <button
            type="button"
            className="live-video__control"
            onClick={(event) => {
              event.stopPropagation();
              onFullscreen?.(event);
            }}
            aria-label={fullscreen ? "Exit fullscreen" : "Open fullscreen"}
          >
            <Icon name="expand" size={16} />
          </button>
        </div>
      </div>
    </div>
  );
}

export default VideoPlayer;
