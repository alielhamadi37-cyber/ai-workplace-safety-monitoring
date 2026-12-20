import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { getSuspectedIncidents } from "../services/incidentService";
import { getModelHealth } from "../services/modelService";
import { listProcessingJobs } from "../services/processingService";
import { getApiUrl } from "../services/api";
import { formatShortDate } from "../utils/format";
import Icon from "../components/common/Icon";
import PageHeading from "../components/common/PageHeading";
import Alert from "../components/ui/Alert";
import Badge from "../components/ui/Badge";
import Button from "../components/ui/Button";
import Card, { CardHeader } from "../components/ui/Card";

const VIOLATION_LABELS = { NO_HELMET: "Missing hard hat", NO_VEST: "Missing vest" };
const RATIO_THRESHOLD = 0.7;
const timeFormat = new Intl.DateTimeFormat(undefined, { hour: "2-digit", minute: "2-digit" });

function sameDay(a, b) {
  return a.getFullYear() === b.getFullYear() && a.getMonth() === b.getMonth() && a.getDate() === b.getDate();
}

function timeAgo(value) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "—";
  const minutes = Math.round((Date.now() - date.getTime()) / 60000);
  if (minutes < 1) return "just now";
  if (minutes < 60) return `${minutes} min ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return `${hours} h ago`;
  return formatShortDate(date);
}

/* Smooth 7-day area chart, drawn in a 300×120 box. */
function AreaChart({ points }) {
  const width = 300;
  const height = 120;
  const max = Math.max(...points.map((point) => point.value), 1);
  const coords = points.map((point, index) => ({
    ...point,
    x: points.length <= 1 ? width / 2 : (index / (points.length - 1)) * width,
    y: height - 12 - (point.value / max) * (height - 30),
  }));
  const line = coords.reduce((path, point, index) => {
    if (index === 0) return `M${point.x},${point.y}`;
    const previous = coords[index - 1];
    const midX = (previous.x + point.x) / 2;
    return `${path} C${midX},${previous.y} ${midX},${point.y} ${point.x},${point.y}`;
  }, "");
  const area = `${line} L${width},${height} L0,${height} Z`;
  const last = coords[coords.length - 1];

  return (
    <div className="glance-chart">
      <svg viewBox={`0 0 ${width} ${height}`} preserveAspectRatio="none" role="img" aria-label="Suspected incidents over the last 7 days">
        <defs>
          <linearGradient id="glance-fill" x1="0" x2="0" y1="0" y2="1">
            <stop offset="0%" stopColor="var(--color-primary)" stopOpacity="0.18" />
            <stop offset="100%" stopColor="var(--color-primary)" stopOpacity="0" />
          </linearGradient>
        </defs>
        {[0.25, 0.5, 0.75].map((ratio) => (
          <line key={ratio} x1="0" x2={width} y1={height * ratio} y2={height * ratio} className="glance-chart__grid" />
        ))}
        <path d={area} fill="url(#glance-fill)" />
        <path d={line} className="glance-chart__line" />
        {last && <circle cx={last.x} cy={last.y} r="3.5" className="glance-chart__dot" />}
      </svg>
      <div className="glance-chart__labels">
        {points.map((point) => <span key={point.key}>{point.label}</span>)}
      </div>
    </div>
  );
}

function SiteView({ job, pendingCount, helmet, vest }) {
  const videoUrl = job?.annotated_video_available ? getApiUrl(job.annotated_video_url) : "";
  const stats = job?.summary_stats || {};
  const workers = Array.isArray(stats.track_ids) ? stats.track_ids.length : null;
  const total = helmet + vest;
  const helmetShare = total ? Math.round((helmet / total) * 100) : 50;

  return (
    <Card className="site-view">
      <div className="site-view__media">
        {videoUrl ? (
          <>
            <video className="site-view__backdrop" src={videoUrl} autoPlay muted loop playsInline aria-hidden="true" tabIndex={-1} />
            <video src={videoUrl} autoPlay muted loop playsInline aria-label="Annotated video from the latest processing job" />
          </>
        ) : (
          <div className="site-view__empty">
            <Icon name="monitoring" size={28} />
            <span>No annotated video yet</span>
            <Link to="/monitoring" className="text-link">Process a site video <Icon name="arrow" size={14} /></Link>
          </div>
        )}
        <div className="site-view__chips">
          <span className="overlay-chip">
            <span className={`status-dot status-dot--${videoUrl ? "danger" : "neutral"}`} />
            {videoUrl ? "Last processed" : "Idle"}
          </span>
          <span className="overlay-chip overlay-chip--strong">{job?.camera_id || "Unassigned camera"}</span>
        </div>
        <div className="site-view__tools">
          <Link to="/monitoring" className="overlay-button" aria-label="Open monitoring"><Icon name="expand" size={16} /></Link>
        </div>
      </div>

      <div className="site-view__strip">
        <div className="site-view__cell">
          <div className="site-view__camera-icon"><Icon name="cameras" size={20} /></div>
          <div className="site-view__cell-title">{job?.camera_id || "No camera yet"}</div>
          <div className="meta-row">
            <span>model <strong>{job?.model_id || "EXP04"}</strong></span>
            <span className="meta-row__sep" />
            <span>device <strong>{job?.device_used || "—"}</strong></span>
          </div>
        </div>
        <div className="site-view__cell">
          <div className="metric-label">Workers tracked</div>
          <div className="metric-value">{workers ?? "—"}</div>
          <dl className="kv-list">
            <div><dt>Frames analysed</dt><dd>{stats.processed_frames ?? "—"}</dd></div>
            <div><dt>Pending review</dt><dd>{pendingCount}</dd></div>
          </dl>
        </div>
        <div className="site-view__cell">
          <div className="metric-label">Violation split</div>
          <div className="metric-value">{total ? `${helmetShare}%` : "—"}<span className="metric-unit"> hard hat</span></div>
          <div className="split-bar" aria-label={`${helmet} missing hard hat, ${vest} missing vest`}>
            <span className="split-bar__a" style={{ flexGrow: total ? helmet : 1 }}>{helmet}</span>
            <span className="split-bar__b" style={{ flexGrow: total ? vest : 1 }}>{vest}</span>
          </div>
          <div className="split-bar__legend">
            <span><span className="legend-dot legend-dot--a" />No hard hat</span>
            <span><span className="legend-dot legend-dot--b" />No vest</span>
          </div>
        </div>
      </div>
    </Card>
  );
}

function GlanceCard({ incidents, pendingCount, now }) {
  const yesterday = new Date(now);
  yesterday.setDate(now.getDate() - 1);
  const todayCount = incidents.filter((incident) => sameDay(new Date(incident.created_at), now)).length;
  const yesterdayCount = incidents.filter((incident) => sameDay(new Date(incident.created_at), yesterday)).length;
  const delta = todayCount - yesterdayCount;

  const points = Array.from({ length: 7 }, (_, index) => {
    const day = new Date(now);
    day.setHours(0, 0, 0, 0);
    day.setDate(day.getDate() - (6 - index));
    return {
      key: day.toISOString(),
      label: index === 6 ? "Today" : new Intl.DateTimeFormat(undefined, { weekday: "short" }).format(day),
      value: incidents.filter((incident) => sameDay(new Date(incident.created_at), day)).length,
    };
  });

  return (
    <Card className="glance-card">
      <CardHeader title="Today at a glance" />
      <div className="glance-card__metrics">
        <div>
          <div className="metric-label">Suspected incidents</div>
          <div className="metric-value metric-value--xl">{todayCount}</div>
          <div className={`delta ${delta > 0 ? "delta--up" : "delta--flat"}`}>
            <Icon name={delta > 0 ? "incidents" : "check"} size={13} />
            {delta === 0 ? "Same as yesterday" : `${delta > 0 ? "+" : ""}${delta} vs yesterday`}
          </div>
        </div>
        <div>
          <div className="metric-label">Pending review</div>
          <div className="metric-value metric-value--xl">{pendingCount}</div>
          <div className="delta delta--flat">of {incidents.length} recorded</div>
        </div>
      </div>
      <AreaChart points={points} />
    </Card>
  );
}

function ModelCard({ health, incidents }) {
  const ratios = incidents.map((incident) => Number(incident.peak_negative_ratio)).filter(Number.isFinite);
  const average = ratios.length ? ratios.reduce((sum, value) => sum + value, 0) / ratios.length : null;
  const min = 0.5;
  const max = 1;
  const position = average == null ? null : Math.min(Math.max((average - min) / (max - min), 0), 1) * 100;
  const thresholdPosition = ((RATIO_THRESHOLD - min) / (max - min)) * 100;
  const ready = health?.real_inference_available;
  const status = !health ? "Unknown" : ready ? "Ready" : "Loads on next video";

  return (
    <Card className="model-card">
      <CardHeader
        title="Detection model"
        action={<Badge variant={ready ? "success" : health ? "warning" : "neutral"}>{status}</Badge>}
      />
      <div className="model-card__row">
        <div>
          <div className="metric-label">Time window</div>
          <div className="metric-value">2.0<span className="metric-unit"> sec</span></div>
        </div>
        <div className="model-card__divider" aria-hidden="true">
          <span>≥ 4 negative obs.</span>
        </div>
        <div className="align-end">
          <div className="metric-label">Sampling</div>
          <div className="metric-value">5<span className="metric-unit"> fps</span></div>
        </div>
      </div>
      <div className="ruler">
        <div className="ruler__head">
          <span className="metric-label">Avg. evidence ratio</span>
          <span className="metric-value">{average == null ? "—" : average.toFixed(2)}</span>
        </div>
        <div className="ruler__scale" aria-hidden="true">
          {Array.from({ length: 41 }, (_, index) => <span key={index} className={index % 10 === 0 ? "ruler__tick ruler__tick--major" : "ruler__tick"} />)}
          <span className="ruler__threshold" style={{ left: `${thresholdPosition}%` }} title="Alert threshold 0.70" />
          {position != null && <span className="ruler__marker" style={{ left: `${position}%` }} />}
        </div>
        <div className="ruler__labels"><span>0.50</span><span>threshold 0.70</span><span>1.00</span></div>
      </div>
    </Card>
  );
}

function CamerasTable({ incidents }) {
  const rows = useMemo(() => {
    const byCamera = new Map();
    incidents.forEach((incident) => {
      const key = incident.camera_id || "Unassigned";
      const row = byCamera.get(key) || { camera: key, total: 0, pending: 0, last: null };
      row.total += 1;
      if (incident.review_status === "PENDING_REVIEW") row.pending += 1;
      if (!row.last || new Date(incident.created_at) > new Date(row.last)) row.last = incident.created_at;
      byCamera.set(key, row);
    });
    return [...byCamera.values()].sort((a, b) => b.pending - a.pending || b.total - a.total).slice(0, 5);
  }, [incidents]);

  return (
    <Card className="cameras-card">
      <CardHeader title="Camera performance" action={<Link to="/analytics" className="text-link">Analytics <Icon name="arrow" size={14} /></Link>} />
      <div className="table-wrap">
        <table className="data-table data-table--clean">
          <thead><tr><th>Camera</th><th>Incidents</th><th>Pending</th><th>Status</th></tr></thead>
          <tbody>
            {rows.map((row) => {
              const tone = row.pending >= 3 ? "danger" : row.pending > 0 ? "warning" : "success";
              const label = tone === "danger" ? "Critical" : tone === "warning" ? "Review" : "Good";
              return (
                <tr key={row.camera}>
                  <td>
                    <div className="cell-stack">
                      <span className="cell-stack__sub">Last seen {timeAgo(row.last)}</span>
                      <span className="cell-stack__main">{row.camera}</span>
                    </div>
                  </td>
                  <td className="num">{row.total}</td>
                  <td className="num">{row.pending}</td>
                  <td><span className={`outline-pill outline-pill--${tone}`}>{label}</span></td>
                </tr>
              );
            })}
            {rows.length === 0 && (
              <tr><td colSpan="4"><div className="empty-state">No incidents recorded yet. Process a video to see cameras here.</div></td></tr>
            )}
          </tbody>
        </table>
      </div>
    </Card>
  );
}

function NeedsAttention({ incidents }) {
  const scroller = useRef(null);
  const pending = incidents.filter((incident) => incident.review_status === "PENDING_REVIEW").slice(0, 8);

  function scroll(direction) {
    scroller.current?.scrollBy({ left: direction * 280, behavior: "smooth" });
  }

  return (
    <Card className="attention-card">
      <CardHeader
        title="Needs attention"
        action={(
          <div className="row" style={{ gap: 4 }}>
            <button type="button" className="icon-button icon-button--plain" aria-label="Previous" onClick={() => scroll(-1)}><Icon name="arrow" size={16} className="flip-x" /></button>
            <button type="button" className="icon-button icon-button--plain" aria-label="Next" onClick={() => scroll(1)}><Icon name="arrow" size={16} /></button>
          </div>
        )}
      />
      {pending.length === 0 ? (
        <div className="empty-state">Nothing waiting for review. Nice work.</div>
      ) : (
        <div className="attention-list" ref={scroller}>
          {pending.map((incident) => (
            <article className="attention-item" key={incident.incident_id}>
              <div className="attention-item__top">
                <span className="attention-item__camera">{incident.camera_id || "Unassigned camera"}</span>
                <span className={`soft-tag soft-tag--${incident.violation_type === "NO_HELMET" ? "danger" : "warning"}`}>
                  {incident.violation_type === "NO_HELMET" ? "High" : "Medium"}
                </span>
              </div>
              <h3 className="attention-item__title">{VIOLATION_LABELS[incident.violation_type] || incident.violation_type}</h3>
              <p className="attention-item__text">
                Worker #{incident.worker_track_id ?? "?"} · {Number(incident.duration_seconds || 0).toFixed(1)} s · ratio {Number(incident.peak_negative_ratio || 0).toFixed(2)}
              </p>
              <div className="attention-item__footer">
                <span className="muted">{timeFormat.format(new Date(incident.created_at))}</span>
                <Link to="/incidents" className="text-link">Review <Icon name="arrow" size={14} /></Link>
              </div>
            </article>
          ))}
        </div>
      )}
    </Card>
  );
}

function fetchOverview() {
  return Promise.allSettled([
    getSuspectedIncidents({ includeSynthetic: false, limit: 200 }),
    listProcessingJobs({ status: "COMPLETED", limit: 5 }),
    getModelHealth(),
  ]);
}

function DashboardPage() {
  const [incidents, setIncidents] = useState(null);
  const [job, setJob] = useState(null);
  const [health, setHealth] = useState(null);
  const [error, setError] = useState("");
  const [refreshing, setRefreshing] = useState(false);

  const [now, setNow] = useState(null);

  const apply = useCallback(([incidentResult, jobResult, healthResult]) => {
    setNow(new Date());
    if (incidentResult.status === "fulfilled") {
      setIncidents(Array.isArray(incidentResult.value) ? incidentResult.value : []);
      setError("");
    } else {
      setIncidents([]);
      setError(incidentResult.reason?.message || "The API could not be reached.");
    }
    if (jobResult.status === "fulfilled" && Array.isArray(jobResult.value)) {
      setJob(jobResult.value.find((item) => item.annotated_video_available) || jobResult.value[0] || null);
    }
    setHealth(healthResult.status === "fulfilled" ? healthResult.value : null);
  }, []);

  useEffect(() => {
    let active = true;
    fetchOverview().then((results) => { if (active) apply(results); });
    return () => { active = false; };
  }, [apply]);

  async function refresh() {
    setRefreshing(true);
    try { apply(await fetchOverview()); } finally { setRefreshing(false); }
  }

  const list = incidents || [];
  const pendingCount = list.filter((incident) => incident.review_status === "PENDING_REVIEW").length;
  const helmet = list.filter((incident) => incident.violation_type === "NO_HELMET").length;
  const vest = list.filter((incident) => incident.violation_type === "NO_VEST").length;

  return (
    <>
      <PageHeading
        title="Overview"
        description="AI-assisted PPE monitoring · every alert is reviewed by a person"
        actions={(
          <>
            <Button variant="secondary" onClick={refresh} loading={refreshing}><Icon name="refresh" size={16} /> Refresh</Button>
            <Link to="/monitoring" className="ui-button ui-button--primary ui-button--medium"><Icon name="plus" size={16} /> Process video</Link>
          </>
        )}
      />

      {error && (
        <Alert type="warning" title="Backend unreachable">
          Live data could not be loaded ({error}). Start the API and refresh.
        </Alert>
      )}

      {incidents === null || !now ? (
        <div className="loading-state"><span className="loading-spinner" /> Loading overview…</div>
      ) : (
        <div className="overview">
          <div className="overview__top">
            <SiteView job={job} pendingCount={pendingCount} helmet={helmet} vest={vest} />
            <div className="overview__side">
              <GlanceCard incidents={list} pendingCount={pendingCount} now={now} />
              <ModelCard health={health} incidents={list} />
            </div>
          </div>
          <div className="overview__bottom">
            <CamerasTable incidents={list} />
            <NeedsAttention incidents={list} />
          </div>
        </div>
      )}
    </>
  );
}

export default DashboardPage;
