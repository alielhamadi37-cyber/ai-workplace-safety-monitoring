import { useEffect, useMemo, useState } from "react";
import { getDashboardData } from "../services/dashboardService";
import { getSampleDashboardData } from "../data/sampleData";
import { dateInputValue, formatShortDate } from "../utils/format";
import { BarChart, TrendChart } from "../components/common/ChartCards";
import PageHeading from "../components/common/PageHeading";
import Alert from "../components/ui/Alert";
import Badge from "../components/ui/Badge";
import Button from "../components/ui/Button";
import Card, { CardHeader } from "../components/ui/Card";
import { useToast } from "../hooks/useToast";

function AnalyticsPage() {
  const notify = useToast();
  const [data, setData] = useState(null);
  const [source, setSource] = useState("loading");
  const [error, setError] = useState("");
  const [report, setReport] = useState("");
  const [toDate, setToDate] = useState(() => dateInputValue(new Date()));
  const [fromDate, setFromDate] = useState(() => {
    const date = new Date();
    date.setDate(date.getDate() - 6);
    return dateInputValue(date);
  });

  useEffect(() => {
    let active = true;
    getDashboardData()
      .then((result) => {
        if (active) {
          setData(result);
          setSource("api");
        }
      })
      .catch((requestError) => {
        if (active) {
          setData(getSampleDashboardData());
          setSource("sample");
          setError(requestError.message || "Analytics API is unavailable.");
        }
      });
    return () => { active = false; };
  }, []);

  const filtered = useMemo(() => (data?.incidents || []).filter((incident) => {
    const date = incident.timestamp ? new Date(incident.timestamp).toISOString().slice(0, 10) : "";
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
        value: filtered.filter((incident) => new Date(incident.timestamp).toISOString().slice(0, 10) === key).length,
      });
      current.setDate(current.getDate() + 1);
    }
    return result;
  }, [filtered, fromDate, toDate]);

  const violationCounts = useMemo(() => ["NO_HELMET", "NO_VEST"].map((violation) => ({
    label: violation,
    value: filtered.filter((incident) => incident.violation_type === violation).length,
  })), [filtered]);

  const cameraCounts = useMemo(() => {
    const counts = new Map();
    filtered.forEach((incident) => counts.set(incident.camera_id, (counts.get(incident.camera_id) || 0) + 1));
    return Array.from(counts, ([label, value]) => ({ label, value })).sort((a, b) => b.value - a.value);
  }, [filtered]);

  function downloadReport() {
    const rows = [
      ["date", "incident_id", "event_id", "camera_id", "violation_type", "confidence", "duration_seconds"],
      ...filtered.map((incident) => [
        incident.timestamp,
        incident.id,
        incident.event_id,
        incident.camera_id,
        incident.violation_type,
        incident.confidence,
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
    setReport(`CSV report prepared from ${filtered.length} ${source === "sample" ? "sample" : "loaded"} incident records.`);
    notify("CSV report downloaded.", "success");
  }

  return (
    <>
      <PageHeading
        eyebrow="Safety performance"
        title="Analytics & reports"
        description="Explore incident records by date, violation type, and camera."
        actions={<Button variant="primary" onClick={downloadReport} disabled={!data}><span>Export CSV</span></Button>}
      />

      {source === "sample" && <Alert type="warning" title="Sample analytics">
        API data is unavailable, so charts use clearly illustrative sample records only. Error: {error}
      </Alert>}
      {source === "api" && <div className="row" style={{ marginBottom: 14 }}><Badge variant="success">Live API data</Badge><span className="muted small-text">Analysis is limited to the latest 100 incidents returned by the API.</span></div>}

      <Card className="section-spacer">
        <div className="ui-card__body">
          <div className="filters">
            <label className="field"><span className="field__label">From</span><input className="input" type="date" value={fromDate} max={toDate || undefined} onChange={(event) => setFromDate(event.target.value)} /></label>
            <label className="field"><span className="field__label">To</span><input className="input" type="date" value={toDate} min={fromDate || undefined} onChange={(event) => setToDate(event.target.value)} /></label>
            <Badge variant={source === "api" ? "success" : "warning"}>{source === "api" ? "API records" : source === "sample" ? "Sample records" : "Loading"}</Badge>
            <span className="muted small-text">{filtered.length} records in selected range</span>
          </div>
        </div>
      </Card>

      {report && <Alert type="info" title="Report generated">{report} The export contains incident records, not an AI-generated safety assessment.</Alert>}

      {!data ? <div className="loading-state"><span className="loading-spinner" /> Loading analytics…</div> : (
        <div className="content-grid grid-2 section-spacer">
          <TrendChart title="Incidents per day" description="Daily counts in the selected range" data={daily} emptyMessage="Select a valid date range." />
          <BarChart title="Incidents by violation type" description="Records within the selected range" items={violationCounts} />
          <BarChart title="Incidents by camera" description="Records within the selected range" items={cameraCounts} />
          <Card>
            <CardHeader title="Safety trend" description="Recorded incident frequency, based on currently loaded records" />
            <div className="ui-card__body">
              {daily.length === 0 ? <div className="empty-state">Select a valid date range.</div> : (
                <>
                  <div className="row" style={{ justifyContent: "space-between", marginBottom: 13 }}>
                    <span className="muted">Incidents in range</span><strong>{filtered.length}</strong>
                  </div>
                  <p className="muted small-text">
                    This report summarizes stored incident records only. It does not infer risk or make safety decisions.
                  </p>
                </>
              )}
            </div>
          </Card>
        </div>
      )}
    </>
  );
}

export default AnalyticsPage;
