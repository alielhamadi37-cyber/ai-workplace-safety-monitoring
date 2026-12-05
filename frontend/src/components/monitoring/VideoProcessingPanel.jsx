import { useCallback, useEffect, useState } from "react";
import Alert from "../ui/Alert";
import Badge from "../ui/Badge";
import Button from "../ui/Button";
import Card, { CardHeader } from "../ui/Card";
import Icon from "../common/Icon";
import { getApiUrl } from "../../services/api";
import { getModelHealth } from "../../services/modelService";
import { adaptProcessingMonitoringStats } from "../../services/monitoringService";
import {
  createProcessingJob,
  getProcessingJob,
  getProcessingJobEvents,
  getProcessingJobFrames,
  getProcessingJobIncidents,
  getProcessingJobSummary,
  listProcessingJobs,
} from "../../services/processingService";
import { formatDate, formatDuration } from "../../utils/format";

function stateBadgeVariant(state) {
  if (state === "COMPLIANT" || state === "PRESENT") return "success";
  if (state === "SUSPECTED_VIOLATION" || state === "SUSPECTED_ABSENT") return "danger";
  return "warning";
}

function jobStatusVariant(status) {
  if (status === "COMPLETED") return "success";
  if (status === "FAILED") return "danger";
  if (status === "RUNNING") return "info";
  return "warning";
}

function VideoProcessingPanel({ cameras = [] }) {
  const [modelHealth, setModelHealth] = useState(null);
  const [healthError, setHealthError] = useState("");
  const [jobs, setJobs] = useState([]);
  const [selectedJob, setSelectedJob] = useState(null);
  const [summary, setSummary] = useState(null);
  const [jobIncidents, setJobIncidents] = useState([]);
  const [jobEvents, setJobEvents] = useState([]);
  const [framesData, setFramesData] = useState({ total: 0, skip: 0, limit: 15, items: [] });
  const [frameStateFilter, setFrameStateFilter] = useState("");
  const [frameSkip, setFrameSkip] = useState(0);

  const [file, setFile] = useState(null);
  const [cameraId, setCameraId] = useState(cameras[0]?.id || "CAM-01");
  const processingFps = "5";
  const [inferenceMode, setInferenceMode] = useState("auto");
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState("");
  const [loadingDetails, setLoadingDetails] = useState(false);

  const loadJobDetails = useCallback(async (jobId, { skip = 0, workerState = "" } = {}) => {
    setLoadingDetails(true);
    try {
      const [jobRes, summaryRes, incidentsRes, eventsRes, framesRes] = await Promise.all([
        getProcessingJob(jobId),
        getProcessingJobSummary(jobId),
        getProcessingJobIncidents(jobId),
        getProcessingJobEvents(jobId),
        getProcessingJobFrames(jobId, { skip, limit: 15, workerState }),
      ]);
      setSelectedJob(jobRes);
      setSummary(summaryRes);
      setJobIncidents(incidentsRes);
      setJobEvents(eventsRes);
      setFramesData(framesRes);
    } finally {
      setLoadingDetails(false);
    }
  }, []);

  const refreshAll = useCallback(async () => {
    try {
      const [healthRes, jobsRes] = await Promise.all([
        getModelHealth(),
        listProcessingJobs({ limit: 20 }),
      ]);
      setModelHealth(healthRes);
      setHealthError("");
      setJobs(jobsRes);
      if (!selectedJob && jobsRes.length > 0) {
        await loadJobDetails(jobsRes[0].job_id);
      }
    } catch (error) {
      setHealthError(error.message || "Could not reach backend processing endpoints.");
    }
  }, [loadJobDetails, selectedJob]);

  useEffect(() => {
    let active = true;
    Promise.all([getModelHealth(), listProcessingJobs({ limit: 20 })])
      .then(([healthRes, jobsRes]) => {
        if (!active) return;
        setModelHealth(healthRes);
        setHealthError("");
        setJobs(jobsRes);
        if (jobsRes.length > 0) {
          const firstId = jobsRes[0].job_id;
          Promise.all([
            getProcessingJob(firstId),
            getProcessingJobSummary(firstId),
            getProcessingJobIncidents(firstId),
            getProcessingJobEvents(firstId),
            getProcessingJobFrames(firstId, { skip: 0, limit: 15 }),
          ]).then(([jobRes, summaryRes, incidentsRes, eventsRes, framesRes]) => {
            if (!active) return;
            setSelectedJob(jobRes);
            setSummary(summaryRes);
            setJobIncidents(incidentsRes);
            setJobEvents(eventsRes);
            setFramesData(framesRes);
          }).catch(() => {});
        }
      })
      .catch((error) => {
        if (active) setHealthError(error.message || "Could not reach backend processing endpoints.");
      });
    return () => { active = false; };
  }, []);

  useEffect(() => {
    if (!selectedJob || !["PENDING", "RUNNING"].includes(selectedJob.status)) {
      return undefined;
    }
    const timer = window.setInterval(async () => {
      try {
        await loadJobDetails(selectedJob.job_id, { skip: frameSkip, workerState: frameStateFilter });
        const jobsRes = await listProcessingJobs({ limit: 20 });
        setJobs(jobsRes);
      } catch {
        // Keep polling gracefully on transient error
      }
    }, 1500);
    return () => window.clearInterval(timer);
  }, [selectedJob, frameSkip, frameStateFilter, loadJobDetails]);

  async function handleSubmit(event) {
    event.preventDefault();
    if (!file) {
      setSubmitError("Select a video file (.mp4, .avi, .mov, .mkv, .webm) before starting a job.");
      return;
    }
    setSubmitting(true);
    setSubmitError("");
    try {
      const created = await createProcessingJob({
        file,
        cameraId: cameraId || null,
        processingFps: Number(processingFps) || 5,
        saveVideo: true,
        inferenceMode,
      });
      setFile(null);
      setFrameSkip(0);
      await loadJobDetails(created.job_id, { skip: 0, workerState: frameStateFilter });
      const jobsRes = await listProcessingJobs({ limit: 20 });
      setJobs(jobsRes);
    } catch (error) {
      setSubmitError(error.message || "Could not start processing job.");
    } finally {
      setSubmitting(false);
    }
  }

  const adapted = selectedJob
    ? adaptProcessingMonitoringStats(selectedJob, summary, jobIncidents, framesData)
    : null;

  return (
    <div className="content-grid" style={{ gap: 18 }}>
      {healthError && (
        <Alert type="danger" title="Backend model service unavailable">
          {healthError}
        </Alert>
      )}

      {modelHealth && !modelHealth.real_inference_available && (
        <Alert type="warning" title="Real EXP04 inference unavailable">
          {modelHealth.reason} Real inference requests will return HTTP 503 rather than silently substituting mock results.
          {modelHealth.mock_inference_allowed && " Explicit mock inference mode can be selected for integration testing."}
        </Alert>
      )}

      <Card>
        <CardHeader
          title="Submit video for PPE processing"
          description="Processed-video mode runs EXP04 on complete video files (not continuous CCTV streaming). Human review is required."
          action={
            modelHealth && (
              <Badge variant={modelHealth.real_inference_available ? "success" : modelHealth.mock_inference_allowed ? "warning" : "danger"}>
                {modelHealth.real_inference_available
                  ? "EXP04 Ready"
                  : modelHealth.mock_inference_allowed
                    ? "Real Unavailable · Mock Permitted"
                    : "Inference Unavailable"}
              </Badge>
            )
          }
        />
        <div className="ui-card__body">
          <form className="filters" onSubmit={handleSubmit}>
            <label className="field">
              <span className="field__label">Video file</span>
              <input
                className="input"
                type="file"
                accept=".mp4,.avi,.mov,.mkv,.webm,video/*"
                onChange={(e) => setFile(e.target.files?.[0] || null)}
              />
            </label>

            <label className="field">
              <span className="field__label">Camera / Source ID</span>
              <select className="select" value={cameraId} onChange={(e) => setCameraId(e.target.value)}>
                {cameras.map((cam) => (
                  <option key={cam.id} value={cam.id}>{cam.id} · {cam.name}</option>
                ))}
                {!cameras.some((c) => c.id === "CAM-UPLOAD") && (
                  <option value="CAM-UPLOAD">CAM-UPLOAD · Manual Upload</option>
                )}
              </select>
            </label>

            <label className="field">
              <span className="field__label">Processing FPS (validated)</span>
              <input
                className="input"
                type="number"
                min="5"
                max="5"
                step="1"
                value={processingFps}
                readOnly
              />
            </label>

            <label className="field">
              <span className="field__label">Inference mode</span>
              <select className="select" value={inferenceMode} onChange={(e) => setInferenceMode(e.target.value)}>
                <option value="auto">Real EXP04 (auto)</option>
                {modelHealth?.mock_inference_allowed && (
                  <option value="mock">Explicit Mock Adapter (test only)</option>
                )}
              </select>
            </label>

            <div className="field" style={{ alignSelf: "end" }}>
              <Button type="submit" loading={submitting}>
                <Icon name="monitoring" size={15} /> Start processing job
              </Button>
            </div>
          </form>

          {submitError && (
            <div style={{ marginTop: 12 }}>
              <Alert type="danger" title="Processing request rejected">{submitError}</Alert>
            </div>
          )}
        </div>
      </Card>

      <div className="content-grid grid-2">
        <Card>
          <CardHeader
            title="Processing jobs"
            description="Recent video processing sessions"
            action={<Button variant="secondary" size="small" onClick={refreshAll}><Icon name="refresh" size={14} /> Refresh</Button>}
          />
          {jobs.length === 0 ? (
            <div className="empty-state">No video processing jobs have been submitted yet.</div>
          ) : (
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr><th>Job</th><th>Source</th><th>Mode</th><th>Status</th><th>Created</th></tr>
                </thead>
                <tbody>
                  {jobs.map((job) => (
                    <tr
                      key={job.job_id}
                      style={{
                        cursor: "pointer",
                        background: selectedJob?.job_id === job.job_id ? "var(--color-surface-muted)" : undefined,
                      }}
                      onClick={() => {
                        setFrameSkip(0);
                        loadJobDetails(job.job_id, { skip: 0, workerState: frameStateFilter });
                      }}
                    >
                      <td>
                        <div className="table-primary">{job.job_id}</div>
                        <div className="table-secondary">{job.camera_id || "No camera"}</div>
                      </td>
                      <td>{job.source_video}</td>
                      <td>
                        <Badge variant={job.is_mock ? "warning" : "info"}>
                          {job.is_mock ? "MOCK" : job.inference_mode.toUpperCase()}
                        </Badge>
                      </td>
                      <td><Badge variant={jobStatusVariant(job.status)}>{job.status}</Badge></td>
                      <td>{formatDate(job.created_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>

        <Card>
          <CardHeader
            title="Annotated output video"
            description={selectedJob ? `${selectedJob.job_id} · ${selectedJob.model_id} v${selectedJob.model_version}` : "Select a job to inspect output"}
            action={selectedJob?.is_mock && <Badge variant="warning">MOCK OUTPUT · NOT REAL YOLO</Badge>}
          />
          <div className="ui-card__body">
            {!selectedJob ? (
              <div className="empty-state">Select a processing job to view results.</div>
            ) : selectedJob.status === "FAILED" ? (
              <Alert type="danger" title="Processing job failed">
                {selectedJob.error_message || "Inference failed."}
              </Alert>
            ) : selectedJob.status !== "COMPLETED" ? (
              <div className="loading-state">
                <span className="loading-spinner" /> Job status: {selectedJob.status}…
              </div>
            ) : selectedJob.annotated_video_available && selectedJob.annotated_video_url ? (
              <video
                key={selectedJob.job_id}
                controls
                style={{ width: "100%", borderRadius: "var(--radius-md)", background: "#111827" }}
                src={getApiUrl(selectedJob.annotated_video_url)}
              />
            ) : (
              <div className="empty-state">No annotated video was saved for this job.</div>
            )}
          </div>
        </Card>
      </div>

      {adapted && (
        <>
          <section className="monitoring-kpis" aria-label="Processed session statistics">
            <Card className="monitoring-kpi">
              <span className="monitoring-kpi__icon monitoring-kpi__icon--blue"><Icon name="monitoring" size={18} /></span>
              <div className="monitoring-kpi__body">
                <span className="monitoring-kpi__label">Processed Frames</span>
                <strong className="monitoring-kpi__value">{adapted.processedFrames ?? "—"}</strong>
                <span className="monitoring-kpi__note">Throughput: {adapted.throughputFps != null ? `${adapted.throughputFps} FPS` : "—"}</span>
              </div>
            </Card>
            <Card className="monitoring-kpi">
              <span className="monitoring-kpi__icon monitoring-kpi__icon--amber"><Icon name="worker" size={18} /></span>
              <div className="monitoring-kpi__body">
                <span className="monitoring-kpi__label">Worker Observations</span>
                <strong className="monitoring-kpi__value">{adapted.workerObservations ?? "—"}</strong>
                <span className="monitoring-kpi__note">
                  {adapted.sessionTrackCount != null
                    ? `${adapted.sessionTrackCount} session-local track ID(s) · not unique identities`
                    : "Observations are per-frame, not unique workers"}
                </span>
              </div>
            </Card>
            <Card className="monitoring-kpi">
              <span className="monitoring-kpi__icon monitoring-kpi__icon--green"><Icon name="shield" size={18} /></span>
              <div className="monitoring-kpi__body">
                <span className="monitoring-kpi__label">Compliant / Unknown</span>
                <strong className="monitoring-kpi__value">
                  {adapted.compliantObservations ?? "—"} / {adapted.unknownObservations ?? "—"}
                </strong>
                <span className="monitoring-kpi__note">UNKNOWN is kept separate and never counted as COMPLIANT</span>
              </div>
            </Card>
            <Card className="monitoring-kpi">
              <span className="monitoring-kpi__icon monitoring-kpi__icon--red"><Icon name="incidents" size={18} /></span>
              <div className="monitoring-kpi__body">
                <span className="monitoring-kpi__label">Suspected / Confirmed</span>
                <strong className="monitoring-kpi__value">
                  {adapted.suspectedIncidents} / {adapted.confirmedViolations}
                </strong>
                <span className="monitoring-kpi__note">Human review required · automatic_alerts = false</span>
              </div>
            </Card>
          </section>

          <div className="content-grid grid-2">
            <Card>
              <CardHeader
                title="Suspected incidents (this session)"
                description="Human review is required. Closing an incident does not confirm a violation."
              />
              {jobIncidents.length === 0 ? (
                <div className="empty-state">No suspected incidents in this session.</div>
              ) : (
                <div className="table-wrap">
                  <table className="data-table">
                    <thead>
                      <tr><th>Incident</th><th>Track</th><th>Violation</th><th>Lifecycle</th><th>Review</th><th>Video Window</th><th>Evidence</th></tr>
                    </thead>
                    <tbody>
                      {jobIncidents.map((inc) => (
                        <tr key={inc.incident_id}>
                          <td>
                            <div className="table-primary">{inc.incident_id}</div>
                            <div className="table-secondary">Ratio: {inc.peak_negative_ratio ?? "—"}</div>
                          </td>
                          <td>#{inc.worker_track_id}</td>
                          <td><Badge variant="danger">{inc.violation_type}</Badge></td>
                          <td><Badge variant="neutral">{inc.lifecycle_status}</Badge></td>
                          <td><Badge variant={inc.confirmed_violation ? "danger" : "warning"}>{inc.review_status}</Badge></td>
                          <td>
                            {inc.opened_at_seconds.toFixed(1)}s → {inc.closed_at_seconds != null ? `${inc.closed_at_seconds.toFixed(1)}s` : "OPEN"}
                            {inc.duration_seconds != null ? ` (${formatDuration(inc.duration_seconds)})` : ""}
                          </td>
                          <td>
                            {inc.evidence_references?.index_url ? (
                              <a href={getApiUrl(inc.evidence_references.index_url)} target="_blank" rel="noreferrer">Open evidence index</a>
                            ) : "?"}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </Card>

            <Card>
              <CardHeader
                title="Worker & PPE frame observations"
                description={`${framesData.total} observations · Lifecycle events: ${jobEvents.length}`}
                action={
                  <select
                    className="select"
                    aria-label="Filter observation state"
                    value={frameStateFilter}
                    onChange={async (e) => {
                      const nextState = e.target.value;
                      setFrameStateFilter(nextState);
                      setFrameSkip(0);
                      if (selectedJob) {
                        await loadJobDetails(selectedJob.job_id, { skip: 0, workerState: nextState });
                      }
                    }}
                  >
                    <option value="">All worker states</option>
                    <option value="COMPLIANT">COMPLIANT</option>
                    <option value="UNKNOWN">UNKNOWN</option>
                    <option value="SUSPECTED_VIOLATION">SUSPECTED_VIOLATION</option>
                  </select>
                }
              />
              {loadingDetails ? (
                <div className="loading-state"><span className="loading-spinner" /> Loading observations…</div>
              ) : framesData.items.length === 0 ? (
                <div className="empty-state">No frame observations recorded for this filter.</div>
              ) : (
                <>
                  <div className="table-wrap">
                    <table className="data-table">
                      <thead>
                        <tr><th>Frame</th><th>Video Time</th><th>Track</th><th>Worker</th><th>Helmet</th><th>Vest</th></tr>
                      </thead>
                      <tbody>
                        {framesData.items.map((obs) => (
                          <tr key={obs.id}>
                            <td>#{obs.frame_index}</td>
                            <td>{obs.timestamp_seconds.toFixed(2)}s</td>
                            <td>{obs.worker_track_id ?? "—"}</td>
                            <td><Badge variant={stateBadgeVariant(obs.worker_state)}>{obs.worker_state}</Badge></td>
                            <td><Badge variant={stateBadgeVariant(obs.helmet_state)}>{obs.helmet_state}</Badge></td>
                            <td><Badge variant={stateBadgeVariant(obs.vest_state)}>{obs.vest_state}</Badge></td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                  <div className="pagination">
                    <span className="muted small-text">
                      Showing {frameSkip + 1}–{Math.min(frameSkip + framesData.limit, framesData.total)} of {framesData.total}
                    </span>
                    <div className="pagination__controls">
                      <Button
                        variant="secondary"
                        size="small"
                        disabled={frameSkip <= 0}
                        onClick={() => {
                          const nextSkip = Math.max(0, frameSkip - framesData.limit);
                          setFrameSkip(nextSkip);
                          loadJobDetails(selectedJob.job_id, { skip: nextSkip, workerState: frameStateFilter });
                        }}
                      >
                        Previous
                      </Button>
                      <Button
                        variant="secondary"
                        size="small"
                        disabled={frameSkip + framesData.limit >= framesData.total}
                        onClick={() => {
                          const nextSkip = frameSkip + framesData.limit;
                          setFrameSkip(nextSkip);
                          loadJobDetails(selectedJob.job_id, { skip: nextSkip, workerState: frameStateFilter });
                        }}
                      >
                        Next
                      </Button>
                    </div>
                  </div>
                </>
              )}
            </Card>
          </div>
        </>
      )}
    </div>
  );
}

export default VideoProcessingPanel;
