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
import { formatDate } from "../../utils/format";
import { humanize } from "../../utils/labels";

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

function VideoProcessingPanel() {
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
  const [cameraId, setCameraId] = useState("");
  const processingFps = 5;
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState("");
  const [loadingDetails, setLoadingDetails] = useState(false);

  // Camera names already used in analysed videos (real data from the backend).
  const knownCameras = [...new Set(jobs.map((job) => job.camera_id).filter(Boolean))];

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
        cameraId: cameraId.trim() || null,
        processingFps,
        saveVideo: true,
        inferenceMode: "auto",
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
        <Alert type="warning" title="Detection model not loaded yet">
          {modelHealth.reason || "The model loads when the first video is analysed."}
        </Alert>
      )}

      <Card>
        <CardHeader
          title="Analyse a site video"
          description="Upload a recorded video. The model checks every worker for a hard hat and a vest, five times per second."
          action={modelHealth && (
            <Badge variant={modelHealth.real_inference_available ? "success" : "warning"}>
              {modelHealth.real_inference_available ? "Model ready" : "Model loading"}
            </Badge>
          )}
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
              <span className="field__label">Camera</span>
              <input
                className="input"
                list="camera-options"
                placeholder="e.g. Grue Nord"
                value={cameraId}
                onChange={(e) => setCameraId(e.target.value)}
              />
              <datalist id="camera-options">
                {knownCameras.map((name) => <option key={name} value={name} />)}
              </datalist>
            </label>

            <div className="field" style={{ alignSelf: "end" }}>
              <Button type="submit" loading={submitting}>
                <Icon name="plus" size={16} /> Analyse video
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
            title="Analysed videos"
            description="Select one to see its results"
            action={<Button variant="secondary" size="small" onClick={refreshAll}><Icon name="refresh" size={14} /> Refresh</Button>}
          />
          {jobs.length === 0 ? (
            <div className="empty-state">No video analysed yet. Upload one above to get started.</div>
          ) : (
            <div className="table-wrap">
              <table className="data-table">
                <thead>
                  <tr><th>Video</th><th>Camera</th><th>Status</th><th>Uploaded</th></tr>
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
                      <td>{job.original_filename || job.source_video}</td>
                      <td>{job.camera_id || "—"}</td>
                      <td><Badge variant={jobStatusVariant(job.status)}>{humanize(job.status)}</Badge></td>
                      <td className="muted">{formatDate(job.created_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>

        <Card>
          <CardHeader
            title="Annotated video"
            description={selectedJob ? `${selectedJob.original_filename || selectedJob.source_video} · ${selectedJob.model_id} v${selectedJob.model_version}` : "Select a video to see the detections"}
          />
          <div className="ui-card__body">
            {!selectedJob ? (
              <div className="empty-state">Select a video to view results.</div>
            ) : selectedJob.status === "FAILED" ? (
              <Alert type="danger" title="Analysis failed">
                {selectedJob.error_message || "Inference failed."}
              </Alert>
            ) : selectedJob.status !== "COMPLETED" ? (
              <div className="loading-state">
                <span className="loading-spinner" /> {humanize(selectedJob.status)}…
              </div>
            ) : selectedJob.annotated_video_available && selectedJob.annotated_video_url ? (
              <video
                key={selectedJob.job_id}
                controls
                className="job-video"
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
                <span className="monitoring-kpi__label">Frames analysed</span>
                <strong className="monitoring-kpi__value">{adapted.processedFrames ?? "—"}</strong>
                <span className="monitoring-kpi__note">{adapted.throughputFps != null ? `${Number(adapted.throughputFps).toFixed(1)} frames per second` : "—"}</span>
              </div>
            </Card>
            <Card className="monitoring-kpi">
              <span className="monitoring-kpi__icon monitoring-kpi__icon--amber"><Icon name="worker" size={18} /></span>
              <div className="monitoring-kpi__body">
                <span className="monitoring-kpi__label">Workers tracked</span>
                <strong className="monitoring-kpi__value">{adapted.sessionTrackCount ?? "—"}</strong>
                <span className="monitoring-kpi__note">{adapted.workerObservations ?? "—"} observations</span>
              </div>
            </Card>
            <Card className="monitoring-kpi">
              <span className="monitoring-kpi__icon monitoring-kpi__icon--green"><Icon name="shield" size={18} /></span>
              <div className="monitoring-kpi__body">
                <span className="monitoring-kpi__label">Compliant / unclear</span>
                <strong className="monitoring-kpi__value">
                  {adapted.compliantObservations ?? "—"} / {adapted.unknownObservations ?? "—"}
                </strong>
                <span className="monitoring-kpi__note">Unclear is never counted as compliant</span>
              </div>
            </Card>
            <Card className="monitoring-kpi">
              <span className="monitoring-kpi__icon monitoring-kpi__icon--red"><Icon name="incidents" size={18} /></span>
              <div className="monitoring-kpi__body">
                <span className="monitoring-kpi__label">Suspected / confirmed</span>
                <strong className="monitoring-kpi__value">
                  {adapted.suspectedIncidents} / {adapted.confirmedViolations}
                </strong>
                <span className="monitoring-kpi__note">Confirmed only after human review</span>
              </div>
            </Card>
          </section>

          <div className="content-grid grid-2">
            <Card>
              <CardHeader
                title="Suspected incidents in this video"
                description="Review them on the Incidents page"
              />
              {jobIncidents.length === 0 ? (
                <div className="empty-state">No suspected incident in this video.</div>
              ) : (
                <div className="table-wrap">
                  <table className="data-table">
                    <thead>
                      <tr><th>Worker</th><th>Violation</th><th>Status</th><th>In video</th><th>Evidence</th></tr>
                    </thead>
                    <tbody>
                      {jobIncidents.map((inc) => (
                        <tr key={inc.incident_id}>
                          <td className="num">#{inc.worker_track_id}</td>
                          <td><Badge variant="danger">{humanize(inc.violation_type)}</Badge></td>
                          <td><Badge variant={inc.confirmed_violation ? "danger" : "warning"}>{humanize(inc.review_status)}</Badge></td>
                          <td className="num">
                            {inc.opened_at_seconds.toFixed(1)}s → {inc.closed_at_seconds != null ? `${inc.closed_at_seconds.toFixed(1)}s` : "open"}
                          </td>
                          <td>
                            {inc.evidence_references?.index_url ? (
                              <a className="text-link" href={getApiUrl(inc.evidence_references.index_url)} target="_blank" rel="noreferrer">Open</a>
                            ) : "—"}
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
                title="Frame by frame"
                description={`${framesData.total} observations · ${jobEvents.length} incident events`}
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
                    <option value="">All states</option>
                    <option value="COMPLIANT">Compliant</option>
                    <option value="UNKNOWN">Unknown</option>
                    <option value="SUSPECTED_VIOLATION">Suspected</option>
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
                        <tr><th>Frame</th><th>Time</th><th>Worker</th><th>State</th><th>Hard hat</th><th>Vest</th></tr>
                      </thead>
                      <tbody>
                        {framesData.items.map((obs) => (
                          <tr key={obs.id}>
                            <td className="num">#{obs.frame_index}</td>
                            <td className="num">{obs.timestamp_seconds.toFixed(1)}s</td>
                            <td className="num">{obs.worker_track_id != null ? `#${obs.worker_track_id}` : "—"}</td>
                            <td><Badge variant={stateBadgeVariant(obs.worker_state)}>{humanize(obs.worker_state)}</Badge></td>
                            <td><Badge variant={stateBadgeVariant(obs.helmet_state)}>{humanize(obs.helmet_state)}</Badge></td>
                            <td><Badge variant={stateBadgeVariant(obs.vest_state)}>{humanize(obs.vest_state)}</Badge></td>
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
