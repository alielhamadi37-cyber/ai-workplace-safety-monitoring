import { useCallback, useEffect, useMemo, useState } from "react";
import { demoDetectionsByCamera, demoMonitoringStats, demoSafetyEvents, demoWorkers } from "../data/monitoringDemoData";
import CameraDetailsModal from "../components/monitoring/CameraDetailsModal";
import CameraGrid from "../components/monitoring/CameraGrid";
import RecentSafetyEvents from "../components/monitoring/RecentSafetyEvents";
import VideoProcessingPanel from "../components/monitoring/VideoProcessingPanel";
import WorkerDetectionPanel from "../components/monitoring/WorkerDetectionPanel";
import Alert from "../components/ui/Alert";
import Badge from "../components/ui/Badge";
import Button from "../components/ui/Button";
import Card from "../components/ui/Card";
import Icon from "../components/common/Icon";
import PageHeading from "../components/common/PageHeading";
import { useToast } from "../hooks/useToast";
import { getModelHealth } from "../services/modelService";
import { getRecentMonitoringEvents } from "../services/monitoringService";
import { loadCameraInventory } from "../services/cameraService";
import { formatDate, isToday } from "../utils/format";
import "../styles/monitoring.css";

const initialInventory = (() => {
  try {
    return { ...loadCameraInventory(), error: "" };
  } catch (error) {
    return { cameras: [], isDemo: false, error: error.message || "Saved camera inventory could not be loaded." };
  }
})();

function getDetectionType(event) {
  if (event.violationType === "NO_HELMET") return "hardhat";
  if (event.violationType === "NO_VEST") return "safety_vest";
  return null;
}

function eventMatchesDetection(event, filter) {
  if (filter === "all") return true;
  if (filter === "worker") return event.workerId != null;
  if (filter === "NO_HELMET") return event.violationType === "NO_HELMET";
  if (filter === "NO_VEST") return event.violationType === "NO_VEST";
  return getDetectionType(event) === filter;
}

function detectionMatchesFilter(detection, filter) {
  if (filter === "all") return true;
  if (filter === "worker") return detection.label === "Person";
  if (filter === "hardhat") return detection.label.toLowerCase().includes("hardhat");
  if (filter === "safety_vest") return detection.label.toLowerCase().includes("vest");
  const worker = demoWorkers.find((item) => item.id === detection.workerTrackId);
  return (filter === "NO_HELMET" && worker?.violationType === "NO_HELMET")
    || (filter === "NO_VEST" && worker?.violationType === "NO_VEST");
}

function LiveMonitoring() {
  const notify = useToast();
  const [inventory] = useState(initialInventory);
  const [monitoringMode, setMonitoringMode] = useState("demo"); // "demo" | "processed" | "live"
  const [modelHealth, setModelHealth] = useState(null);
  const [activeDemoAlertId, setActiveDemoAlertId] = useState(null);
  const [selectedCameraId, setSelectedCameraId] = useState("all");
  const [statusFilter, setStatusFilter] = useState("all");
  const [detectionFilter, setDetectionFilter] = useState("all");
  const [selectedCamera, setSelectedCamera] = useState(null);
  const [events, setEvents] = useState([]);
  const [eventsLoading, setEventsLoading] = useState(true);
  const [eventsError, setEventsError] = useState("");
  const [lastChecked, setLastChecked] = useState(null);
  const [clock, setClock] = useState(() => new Date());
  const [fullscreenCameraId, setFullscreenCameraId] = useState(null);
  const [refreshing, setRefreshing] = useState(false);

  const demoMode = monitoringMode === "demo";
  const allCameras = inventory.cameras;
  const demoInventory = inventory.isDemo;
  const activeCameras = allCameras.filter(
    (camera) => camera.connectionVerified === true && camera.status === "connected",
  ).length;
  const connected = activeCameras > 0;

  const fetchEvents = useCallback(async () => {
    const records = await getRecentMonitoringEvents();
    return records.map((record) => ({
      id: record.event_id || `INC-${record.id}`,
      incidentId: record.id,
      workerId: record.worker_track_id,
      cameraId: record.camera_id,
      violationType: record.violation_type,
      timestamp: record.timestamp,
      confidence: record.confidence,
      isDemo: false,
    }));
  }, []);

  useEffect(() => {
    let active = true;
    fetchEvents()
      .then((records) => { if (active) setEvents(records); })
      .catch((error) => { if (active) setEventsError(error.message || "The incidents API could not be reached."); })
      .finally(() => {
        if (active) {
          setLastChecked(new Date());
          setEventsLoading(false);
        }
      });

    getModelHealth()
      .then((health) => { if (active) setModelHealth(health); })
      .catch(() => { if (active) setModelHealth(null); });

    return () => { active = false; };
  }, [fetchEvents]);

  async function refreshEvents() {
    setRefreshing(true);
    setEventsLoading(true);
    setEventsError("");
    try {
      const [records, health] = await Promise.all([
        fetchEvents(),
        getModelHealth().catch(() => null),
      ]);
      setEvents(records);
      if (health) setModelHealth(health);
    } catch (error) {
      setEvents([]);
      setEventsError(error.message || "The incidents API could not be reached.");
    } finally {
      setLastChecked(new Date());
      setEventsLoading(false);
      setRefreshing(false);
    }
  }

  useEffect(() => {
    const timer = window.setInterval(() => setClock(new Date()), 1000);
    return () => window.clearInterval(timer);
  }, []);

  useEffect(() => {
    function onFullscreenChange() {
      const activeId = document.fullscreenElement?.id?.replace(/^camera-feed-/, "") || null;
      setFullscreenCameraId(activeId);
    }
    document.addEventListener("fullscreenchange", onFullscreenChange);
    return () => document.removeEventListener("fullscreenchange", onFullscreenChange);
  }, []);

  const displayedCameras = useMemo(() => {
    return allCameras.filter((camera) => {
      const matchesCamera = selectedCameraId === "all" || camera.id === selectedCameraId;
      const verifiedConnected = camera.connectionVerified === true && camera.status === "connected";
      const matchesStatus = statusFilter === "all"
        || (statusFilter === "connected" && verifiedConnected)
        || (statusFilter === "unverified" && !verifiedConnected);
      return matchesCamera && matchesStatus;
    });
  }, [allCameras, selectedCameraId, statusFilter]);

  const visibleEvents = useMemo(() => {
    const source = demoMode
      ? demoSafetyEvents.map((event) => ({ ...event, isDemo: true }))
      : events;
    return source.filter((event) => {
      const matchesCamera = selectedCameraId === "all" || event.cameraId === selectedCameraId;
      return matchesCamera && eventMatchesDetection(event, detectionFilter);
    });
  }, [demoMode, events, selectedCameraId, detectionFilter]);

  const demoViolationEvents = useMemo(
    () => visibleEvents.filter((event) => event.isDemo && ["NO_HELMET", "NO_VEST"].includes(event.violationType)),
    [visibleEvents],
  );

  useEffect(() => {
    if (!demoMode || demoViolationEvents.length === 0) {
      return undefined;
    }

    let eventIndex = 0;
    let timer;
    function showNextAlert() {
      setActiveDemoAlertId(demoViolationEvents[eventIndex].id);
      timer = window.setTimeout(() => {
        setActiveDemoAlertId(null);
        timer = window.setTimeout(() => {
          eventIndex = (eventIndex + 1) % demoViolationEvents.length;
          showNextAlert();
        }, 1000);
      }, 5000);
    }

    timer = window.setTimeout(showNextAlert, 0);
    return () => window.clearTimeout(timer);
  }, [demoMode, demoViolationEvents]);

  const effectiveDemoAlertId = demoMode && demoViolationEvents.length > 0 ? activeDemoAlertId : null;

  const visibleWorkers = useMemo(() => {
    if (!demoMode) return [];
    return demoWorkers.filter((worker) => {
      const matchesCamera = selectedCameraId === "all" || worker.cameraId === selectedCameraId;
      const matchesType = detectionFilter === "all"
        || detectionFilter === "worker"
        || (detectionFilter === "NO_HELMET" && worker.violationType === "NO_HELMET")
        || (detectionFilter === "NO_VEST" && worker.violationType === "NO_VEST")
        || (detectionFilter === "hardhat" && worker.hardhat !== "uncertain")
        || (detectionFilter === "safety_vest" && worker.vest !== "uncertain");
      return matchesCamera && matchesType;
    });
  }, [demoMode, selectedCameraId, detectionFilter]);

  const workerCounts = useMemo(() => visibleWorkers.reduce((counts, worker) => {
    counts[worker.cameraId] = (counts[worker.cameraId] || 0) + 1;
    return counts;
  }, {}), [visibleWorkers]);

  const detectionsByCamera = useMemo(() => Object.fromEntries(
    Object.entries(demoDetectionsByCamera).map(([cameraId, detections]) => [
      cameraId,
      demoMode ? detections.filter((detection) => detectionMatchesFilter(detection, detectionFilter)) : [],
    ]),
  ), [demoMode, detectionFilter]);

  const violationsToday = useMemo(() => events.filter((event) => isToday(event.timestamp)).length, [events]);
  const nowText = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "medium" }).format(clock);

  async function toggleFullscreen(camera) {
    const target = document.getElementById(`camera-feed-${camera.id}`);
    if (!target) {
      notify("The selected video panel is not available.", "error");
      return;
    }
    try {
      if (document.fullscreenElement === target) {
        await document.exitFullscreen();
      } else {
        await target.requestFullscreen();
      }
    } catch (error) {
      notify(`Fullscreen is unavailable: ${error.message}`, "error");
    }
  }

  return (
    <div className="live-monitoring-page">
      <PageHeading
        eyebrow="Site surveillance"
        title="Monitoring & Video Processing"
        description="Switch cleanly between demonstration mode, real processed-video analysis, and live camera status."
        actions={
          <>
            <Button variant="secondary" onClick={refreshEvents} loading={refreshing}>
              <Icon name="refresh" size={15} /> Refresh
            </Button>
            {monitoringMode !== "processed" && (
              <Button
                variant="secondary"
                onClick={() => {
                  const camera = displayedCameras.find((item) => item.id === fullscreenCameraId)
                    || displayedCameras[0];
                  if (camera) toggleFullscreen(camera);
                  else notify("No camera panel is available for fullscreen.", "warning");
                }}
                disabled={displayedCameras.length === 0}
              >
                <Icon name="expand" size={15} /> Fullscreen
              </Button>
            )}
          </>
        }
      />

      <div className="monitoring-statusbar">
        <div className="monitoring-statusbar__connection">
          <span className={`monitoring-statusbar__pulse ${modelHealth?.real_inference_available || connected ? "monitoring-statusbar__pulse--connected" : ""}`} />
          <span>
            {monitoringMode === "demo"
              ? "Demonstration Mode"
              : monitoringMode === "processed"
                ? "Processed-Video Mode"
                : "Live Camera Mode (Unavailable)"}
          </span>
          {monitoringMode === "demo" && <Badge variant="warning">DEMO MODE · PRERECORDED CLIP</Badge>}
          {monitoringMode === "processed" && (
            <Badge variant={modelHealth?.real_inference_available ? "success" : "warning"}>
              {modelHealth?.real_inference_available ? "EXP04 READY" : "REAL INFERENCE UNAVAILABLE"}
            </Badge>
          )}
          {monitoringMode === "live" && <Badge variant="neutral">No continuous CCTV stream</Badge>}
        </div>

        <div className="row" style={{ flexWrap: "wrap", gap: 8 }}>
          <Button
            size="small"
            variant={monitoringMode === "demo" ? "primary" : "secondary"}
            onClick={() => setMonitoringMode("demo")}
          >
            Demonstration mode
          </Button>
          <Button
            size="small"
            variant={monitoringMode === "processed" ? "primary" : "secondary"}
            onClick={() => setMonitoringMode("processed")}
          >
            Processed-video mode
          </Button>
          <Button
            size="small"
            variant={monitoringMode === "live" ? "primary" : "secondary"}
            onClick={() => setMonitoringMode("live")}
          >
            Live camera mode
          </Button>
          <div className="monitoring-statusbar__clock">
            <Icon name="calendar" size={14} />
            <time>{nowText}</time>
          </div>
        </div>
      </div>

      {monitoringMode === "processed" ? (
        <VideoProcessingPanel cameras={allCameras} />
      ) : (
        <>
          {demoMode && (
            <Alert type="warning" title="DEMO MODE · DEMO DATA">
              Worker records, camera counts, and event examples below use static demonstration data and the prerecorded <code>test_videos/chantier.mp4</code> clip—not live CCTV or YOLO detections.
            </Alert>
          )}
          {monitoringMode === "live" && (
            <Alert type="info" title="Continuous live camera streaming is not available">
              The validated EXP04 AI package currently processes complete video files rather than continuous RTSP/CCTV streams. Use <strong>Processed-video mode</strong> to analyze uploaded videos.
            </Alert>
          )}
          {inventory.error && <Alert type="danger" title="Camera inventory unavailable">{inventory.error}</Alert>}
          {eventsError && !demoMode && <Alert type="danger" title="Incident API unavailable">{eventsError} Safety events are not being replaced with sample records.</Alert>}

          <section className="monitoring-kpis" aria-label="Monitoring statistics">
            <Card className="monitoring-kpi">
              <span className="monitoring-kpi__icon monitoring-kpi__icon--amber"><Icon name="cameras" size={18} /></span>
              <div className="monitoring-kpi__body">
                <span className="monitoring-kpi__label">Active Cameras</span>
                <strong className="monitoring-kpi__value">{activeCameras} / {allCameras.length}</strong>
                <span className="monitoring-kpi__note">Only service-verified camera connections count as active</span>
              </div>
            </Card>
            <Card className="monitoring-kpi">
              <span className="monitoring-kpi__icon monitoring-kpi__icon--blue"><Icon name="worker" size={18} /></span>
              <div className="monitoring-kpi__body">
                <span className="monitoring-kpi__label">Workers Detected</span>
                <strong className="monitoring-kpi__value">{demoMode ? demoMonitoringStats.workersDetected : "—"}</strong>
                <span className="monitoring-kpi__note">{demoMode ? "DEMO DATA · not live" : "Live tracking not configured"}</span>
              </div>
            </Card>
            <Card className="monitoring-kpi">
              <span className="monitoring-kpi__icon monitoring-kpi__icon--red"><Icon name="incidents" size={18} /></span>
              <div className="monitoring-kpi__body">
                <span className="monitoring-kpi__label">Violations Today</span>
                <strong className="monitoring-kpi__value">{demoMode ? demoMonitoringStats.violationsToday : eventsError ? "—" : violationsToday}</strong>
                <span className="monitoring-kpi__note">{demoMode ? "DEMO DATA · example count" : "Stored incidents · latest 100 records"}</span>
              </div>
            </Card>
            <Card className="monitoring-kpi">
              <span className={`monitoring-kpi__icon ${modelHealth?.real_inference_available ? "monitoring-kpi__icon--green" : "monitoring-kpi__icon--neutral"}`}><Icon name="shield" size={18} /></span>
              <div className="monitoring-kpi__body">
                <span className="monitoring-kpi__label">Model Readiness</span>
                <strong className="monitoring-kpi__value monitoring-kpi__value--status">
                  {demoMode ? "Demo mode" : modelHealth?.real_inference_available ? "EXP04 Ready" : "Offline"}
                </strong>
                <span className="monitoring-kpi__note">
                  {demoMode ? "Static overlays only" : (modelHealth?.reason || "Live CCTV streaming unavailable")}
                </span>
              </div>
            </Card>
          </section>

          <section className="monitoring-toolbar" aria-label="Camera and detection filters">
            <div className="monitoring-toolbar__title">
              <div>
                <h2>Camera feeds</h2>
                <p>{demoInventory ? "DEMO CAMERA INVENTORY · Connections unverified" : "Connection states are provided by camera inventory only"}</p>
              </div>
              <Badge variant={demoInventory ? "warning" : "neutral"}>{displayedCameras.length} / {allCameras.length} cameras</Badge>
            </div>
            <div className="monitoring-filters">
              <label className="field">
                <span className="field__label">Camera</span>
                <select className="select" value={selectedCameraId} onChange={(event) => setSelectedCameraId(event.target.value)}>
                  <option value="all">All cameras</option>
                  {allCameras.map((camera) => <option value={camera.id} key={camera.id}>{camera.id} · {camera.name}</option>)}
                </select>
              </label>
              <label className="field">
                <span className="field__label">Camera status</span>
                <select className="select" value={statusFilter} onChange={(event) => setStatusFilter(event.target.value)}>
                  <option value="all">All statuses</option>
                  <option value="unverified">Unverified</option>
                  <option value="connected">Connected</option>
                </select>
              </label>
              <label className="field">
                <span className="field__label">Detection type</span>
                <select className="select" value={detectionFilter} onChange={(event) => setDetectionFilter(event.target.value)}>
                  <option value="all">All detections</option>
                  <option value="worker">Person / worker</option>
                  <option value="hardhat">Hardhat</option>
                  <option value="safety_vest">Safety vest</option>
                  <option value="NO_HELMET">NO_HELMET</option>
                  <option value="NO_VEST">NO_VEST</option>
                </select>
              </label>
            </div>
          </section>

          <CameraGrid
            cameras={displayedCameras}
            detectionsByCamera={detectionsByCamera}
            demoInventory={demoInventory}
            demoMode={demoMode}
            workerCounts={workerCounts}
            workers={visibleWorkers}
            events={visibleEvents}
            activeDemoAlertId={effectiveDemoAlertId}
            fullscreenCameraId={fullscreenCameraId}
            onOpenDetails={setSelectedCamera}
            onFullscreen={toggleFullscreen}
          />

          <section className="monitoring-lower-grid">
            {demoMode && !eventsLoading && !eventsError && (
              <div className="monitoring-source-note">
                <Icon name="info" size={14} />
                Demo event records are shown. Switch to Processed-video mode for AI job results.
              </div>
            )}
            {eventsLoading && !demoMode ? (
              <Card><div className="loading-state"><span className="loading-spinner" /> Loading stored safety events…</div></Card>
            ) : (
              <RecentSafetyEvents events={visibleEvents} demoMode={demoMode} />
            )}
            <WorkerDetectionPanel workers={visibleWorkers} demoMode={demoMode} />
          </section>

          {!demoMode && lastChecked && (
            <p className="monitoring-refresh-note">
              Last checked {formatDate(lastChecked)} · event source: GET /incidents/ · maximum 100 records
            </p>
          )}

          <CameraDetailsModal
            camera={selectedCamera}
            onClose={() => setSelectedCamera(null)}
            demoInventory={demoInventory}
          />
        </>
      )}
    </div>
  );
}

export default LiveMonitoring;
