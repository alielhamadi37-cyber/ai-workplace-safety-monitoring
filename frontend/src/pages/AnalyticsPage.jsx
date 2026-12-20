import { useEffect, useMemo, useState } from "react";
import { getSuspectedIncidents } from "../services/incidentService";
import { dateInputValue, formatShortDate } from "../utils/format";
import { humanize } from "../utils/labels";
import { BarChart, TrendChart } from "../components/common/ChartCards";
import PageHeading from "../components/common/PageHeading";
import Alert from "../components/ui/Alert";
import Button from "../components/ui/Button";
import Card, { CardHeader } from "../components/ui/Card";
import { useToast } from "../hooks/useToast";

function AnalyticsPage() {
  const notify = useToast();
  const [data, setData] = useState(null);
  const [error, setError] = useState("");
  const [toDate, setToDate] = useState(() => dateInputValue(new Date()));
  const [fromDate, setFromDate] = useState(() => {
    const date = new Date();
    date.setDate(date.getDate() - 6);
    return dateInputValue(date);
  });

  useEffect(() => {
    let active = true;
    getSuspectedIncidents({ includeSynthetic: false, limit: 200 })
      .then((incidents) => { if (active) setData({ incidents }); })
      .catch((requestError) => {
        if (active) {
          setData({ incidents: [] });
          setError(requestError.message || "Analytics API is unavailable.");
        }
      });
    return () => { active = false; };
  }, []);

  const filtered = useMemo(() => (data?.incidents || []).filter((incident) => {
    const date = incident.created_at ? new Date(incident.created_at).toISOString().slice(0, 10) : "";
    return (!fromDate || date >= fromDate) && (!toDate || date <= toDate);
  }), [data, fromDate, toDate]);

  const daily = useMemo(() => {
    if (!fromDate || !toDate || fromDate > toDate) return [];
    const result = [];
    const current = new Date(`${fromDate}T00:00:00`);
    const end = new Date(`${toDate}T00:00:00`);
    while (current <= end && result.length < 31) {
      const key = dateInputValue(current);
      result.push({
        label: formatShortDate(current),
        value: filtered.filter((incident) => new Date(incident.created_at).toISOString().slice(0, 10) === key).length,
      });
      current.setDate(current.getDate() + 1);
    }
    return result;
  }, [filtered, fromDate, toDate]);

  const violationCounts = useMemo(() => ["NO_HELMET", "NO_VEST"].map((violation) => ({
    label: humanize(violation),
    value: filtered.filter((incident) => incident.violation_type === violation).length,
  })), [filtered]);

  const cameraCounts = useMemo(() => {
    const counts = new Map();
    filtered.forEach((incident) => {
      const camera = incident.camera_id || "Unassigned";
      counts.set(camera, (counts.get(camera) || 0) + 1);
    });
    return Array.from(counts, ([label, value]) => ({ label, value })).sort((a, b) => b.value - a.value);
  }, [filtered]);

  function downloadReport() {
    const rows = [
      ["detected_at", "incident_id", "camera_id", "worker_track_id", "violation_type", "review_status", "evidence_ratio", "duration_seconds"],
      ...filtered.map((incident) => [
        incident.created_at,
        incident.incident_id,
        incident.camera_id,
        incident.worker_track_id,
        incident.violation_type,
        incident.review_status,
        incident.peak_negative_ratio,
        incident.duration_seconds,
      ]),
    ];
    const csv = rows.map((row) => row.map((field) => `"${String(field ?? "").replaceAll('"', '""')}"`).join(",")).join("\n");
    const url = URL.createObjectURL(new Blob([csv], { type: "text/csv;charset=utf-8" }));
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = `safety-incidents-${fromDate || "all"}-to-${toDate || "all"}.csv`;
    anchor.click();
    URL.revokeObjectURL(url);
    notify("CSV report downloaded.", "success");
  }

  return (
    <>
      <PageHeading
        title="Analytics"
        description="Suspected incidents by day, type and camera."
        actions={<Button variant="secondary" onClick={downloadReport} disabled={!data}>Export CSV</Button>}
      />

      {error && <Alert type="warning" title="Backend unreachable">{error}</Alert>}

      <Card>
        <div className="ui-card__body">
          <div className="filters">
            <label className="field"><span className="field__label">From</span><input className="input" type="date" value={fromDate} max={toDate || undefined} onChange={(event) => setFromDate(event.target.value)} /></label>
            <label className="field"><span className="field__label">To</span><input className="input" type="date" value={toDate} min={fromDate || undefined} onChange={(event) => setToDate(event.target.value)} /></label>
            <span className="muted filters__count">{filtered.length} incidents in range</span>
          </div>
        </div>
      </Card>

      {!data ? <div className="loading-state"><span className="loading-spinner" /> Loading analytics…</div> : (
        <div className="content-grid grid-2 section-spacer">
          <TrendChart title="Incidents per day" description="Daily counts in the selected range" data={daily} emptyMessage="Select a valid date range." />
          <BarChart title="Incidents by violation type" description="Records within the selected range" items={violationCounts} />
          <BarChart title="Incidents by camera" description="Records within the selected range" items={cameraCounts} />
          <Card>
            <CardHeader title="Review outcome" description="What reviewers decided" />
            <div className="ui-card__body">
              <dl className="kv-list kv-list--large">
                {["PENDING_REVIEW", "CONFIRMED_VIOLATION", "DISMISSED", "INCONCLUSIVE"].map((status) => (
                  <div key={status}>
                    <dt>{humanize(status)}</dt>
                    <dd>{filtered.filter((incident) => incident.review_status === status).length}</dd>
                  </div>
                ))}
              </dl>
            </div>
          </Card>
        </div>
      )}
    </>
  );
}

export default AnalyticsPage;
