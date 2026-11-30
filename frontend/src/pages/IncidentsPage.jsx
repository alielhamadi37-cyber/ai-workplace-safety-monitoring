import { useEffect, useMemo, useState } from "react";
import PageHeading from "../components/common/PageHeading";
import IncidentDetails from "../components/common/IncidentDetails";
import Icon from "../components/common/Icon";
import Alert from "../components/ui/Alert";
import Badge from "../components/ui/Badge";
import Button from "../components/ui/Button";
import Card from "../components/ui/Card";
import Modal from "../components/ui/Modal";
import { useToast } from "../hooks/useToast";
import { deleteIncident, getIncidents } from "../services/incidentService";
import { formatConfidence, formatDate, formatDuration, isHttpUrl } from "../utils/format";

const pageSize = 10;

function IncidentsPage() {
  const notify = useToast();
  const [incidents, setIncidents] = useState([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  const [search, setSearch] = useState("");
  const [violation, setViolation] = useState("");
  const [fromDate, setFromDate] = useState("");
  const [toDate, setToDate] = useState("");
  const [page, setPage] = useState(1);
  const [selectedIncident, setSelectedIncident] = useState(null);
  const [incidentToDelete, setIncidentToDelete] = useState(null);
  const [deleting, setDeleting] = useState(false);

  async function refreshIncidents() {
    setLoading(true);
    setLoadError("");
    try {
      const results = await getIncidents({ limit: 100 });
      setIncidents(results);
    } catch (error) {
      setLoadError(error.message || "Could not load incidents.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    let active = true;
    getIncidents({ limit: 100 })
      .then((results) => { if (active) setIncidents(results); })
      .catch((error) => { if (active) setLoadError(error.message || "Could not load incidents."); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, []);

  const filtered = useMemo(() => incidents.filter((incident) => {
    const query = search.trim().toLowerCase();
    const matchesSearch = !query || [
      incident.id,
      incident.event_id,
      incident.camera_id,
      incident.worker_track_id,
      incident.violation_type,
    ].some((value) => String(value ?? "").toLowerCase().includes(query));
    const date = incident.timestamp ? new Date(incident.timestamp).toISOString().slice(0, 10) : "";
    return matchesSearch
      && (!violation || incident.violation_type === violation)
      && (!fromDate || date >= fromDate)
      && (!toDate || date <= toDate);
  }), [incidents, search, violation, fromDate, toDate]);

  const pageCount = Math.max(1, Math.ceil(filtered.length / pageSize));
  const pageRows = filtered.slice((page - 1) * pageSize, page * pageSize);

  function resetPage() {
    setPage(1);
  }

  async function confirmDelete() {
    if (!incidentToDelete) return;
    setDeleting(true);
    try {
      await deleteIncident(incidentToDelete.id);
      setIncidents((current) => current.filter((incident) => incident.id !== incidentToDelete.id));
      setIncidentToDelete(null);
      notify("Incident deleted.", "success");
    } catch (error) {
      notify(`Could not delete incident: ${error.message}`, "error");
    } finally {
      setDeleting(false);
    }
  }

  return (
    <>
      <PageHeading
        eyebrow="Event records"
        title="Incident management"
        description="Review confirmed incident records returned by the safety monitoring API."
        actions={<Button variant="secondary" onClick={refreshIncidents} loading={loading}><Icon name="refresh" size={15} /> Refresh</Button>}
      />

      {loadError && (
        <Alert type="danger" title="Incident service unavailable">
          {loadError} This page does not substitute sample records for live incident data.
        </Alert>
      )}

      <Card>
        <div className="ui-card__body">
          <div className="filters">
            <label className="search-field">
              <span className="sr-only">Search incidents</span>
              <Icon name="search" size={15} />
              <input className="input" type="search" value={search} placeholder="Search ID, event, camera…" onChange={(event) => { setSearch(event.target.value); resetPage(); }} />
            </label>
            <label className="field">
              <span className="field__label">Violation type</span>
              <select className="select" value={violation} onChange={(event) => { setViolation(event.target.value); resetPage(); }}>
                <option value="">All violations</option>
                <option value="NO_HELMET">NO_HELMET</option>
                <option value="NO_VEST">NO_VEST</option>
              </select>
            </label>
            <label className="field">
              <span className="field__label">From</span>
              <input className="input" type="date" value={fromDate} onChange={(event) => { setFromDate(event.target.value); resetPage(); }} />
            </label>
            <label className="field">
              <span className="field__label">To</span>
              <input className="input" type="date" value={toDate} onChange={(event) => { setToDate(event.target.value); resetPage(); }} />
            </label>
            <Badge variant="neutral">{incidents.length} loaded · API limit 100</Badge>
          </div>
        </div>

        {loading ? (
          <div className="loading-state"><span className="loading-spinner" /> Loading incidents…</div>
        ) : !loadError && pageRows.length === 0 ? (
          <div className="empty-state">{incidents.length === 0 ? "No incident records are available." : "No incidents match the selected filters."}</div>
        ) : (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Incident / Event</th><th>Camera</th><th>Worker</th><th>Violation</th><th>Confidence</th><th>Duration</th><th>Timestamp</th><th>Evidence</th><th aria-label="Actions" />
                </tr>
              </thead>
              <tbody>
                {pageRows.map((incident) => (
                  <tr key={incident.id}>
                    <td><div className="table-primary">#{incident.id}</div><div className="table-secondary">{incident.event_id}</div></td>
                    <td>{incident.camera_id}</td>
                    <td>{incident.worker_track_id ?? "—"}</td>
                    <td><Badge variant={incident.violation_type === "NO_HELMET" ? "danger" : "warning"}>{incident.violation_type}</Badge></td>
                    <td>{formatConfidence(incident.confidence)}</td>
                    <td>{formatDuration(incident.duration_seconds)}</td>
                    <td>{formatDate(incident.timestamp)}</td>
                    <td>{incident.image_path ? (isHttpUrl(incident.image_path) ? <a href={incident.image_path} target="_blank" rel="noreferrer">View image</a> : <span title={incident.image_path}>Path recorded</span>) : "—"}</td>
                    <td>
                      <div className="table-actions">
                        <button className="icon-button" type="button" aria-label={`View incident ${incident.id}`} onClick={() => setSelectedIncident(incident)}><Icon name="eye" size={15} /></button>
                        <button className="icon-button" type="button" aria-label={`Delete incident ${incident.id}`} onClick={() => setIncidentToDelete(incident)}><Icon name="trash" size={15} /></button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        <div className="pagination">
          <span className="muted small-text">Showing {filtered.length === 0 ? 0 : (page - 1) * pageSize + 1}–{Math.min(page * pageSize, filtered.length)} of {filtered.length}</span>
          <div className="pagination__controls">
            <Button variant="secondary" size="small" disabled={page <= 1} onClick={() => setPage((current) => current - 1)}>Previous</Button>
            <span className="small-text">Page {page} of {pageCount}</span>
            <Button variant="secondary" size="small" disabled={page >= pageCount} onClick={() => setPage((current) => current + 1)}>Next</Button>
          </div>
        </div>
      </Card>

      <Modal open={Boolean(selectedIncident)} onClose={() => setSelectedIncident(null)} title={`Incident ${selectedIncident?.id ?? ""}`} size="large">
        <IncidentDetails incident={selectedIncident} />
      </Modal>
      <Modal
        open={Boolean(incidentToDelete)}
        onClose={() => !deleting && setIncidentToDelete(null)}
        title="Delete incident?"
        footer={<>
          <Button variant="secondary" onClick={() => setIncidentToDelete(null)} disabled={deleting}>Cancel</Button>
          <Button variant="danger" onClick={confirmDelete} loading={deleting}>Delete incident</Button>
        </>}
      >
        <p>This will permanently delete incident <strong>#{incidentToDelete?.id}</strong> from the backend. This action cannot be undone.</p>
      </Modal>
    </>
  );
}

export default IncidentsPage;
