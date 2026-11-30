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
import {
  deleteIncident,
  getIncidents,
  getSuspectedIncidents,
  reviewSuspectedIncident,
} from "../services/incidentService";
import { formatConfidence, formatDate, formatDuration, isHttpUrl } from "../utils/format";

const pageSize = 10;

function reviewBadgeVariant(status) {
  if (status === "CONFIRMED_VIOLATION") return "danger";
  if (status === "DISMISSED") return "success";
  if (status === "INCONCLUSIVE") return "neutral";
  return "warning";
}

function IncidentsPage() {
  const notify = useToast();
  const [activeTab, setActiveTab] = useState("suspected"); // "suspected" | "legacy"
  const [suspectedIncidents, setSuspectedIncidents] = useState([]);
  const [incidents, setIncidents] = useState([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  const [search, setSearch] = useState("");
  const [violation, setViolation] = useState("");
  const [reviewFilter, setReviewFilter] = useState("");
  const [includeSynthetic, setIncludeSynthetic] = useState(true);
  const [fromDate, setFromDate] = useState("");
  const [toDate, setToDate] = useState("");
  const [page, setPage] = useState(1);
  const [selectedIncident, setSelectedIncident] = useState(null);
  const [incidentToDelete, setIncidentToDelete] = useState(null);
  const [deleting, setDeleting] = useState(false);

  const [reviewNotes, setReviewNotes] = useState("");
  const [reviewedBy, setReviewedBy] = useState("safety_supervisor");
  const [submittingReview, setSubmittingReview] = useState(false);

  async function refreshAll() {
    setLoading(true);
    setLoadError("");
    try {
      const [suspectedRes, legacyRes] = await Promise.all([
        getSuspectedIncidents({ includeSynthetic, limit: 100 }),
        getIncidents({ limit: 100 }),
      ]);
      setSuspectedIncidents(suspectedRes);
      setIncidents(legacyRes);
    } catch (error) {
      setLoadError(error.message || "Could not load incidents.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    let active = true;
    Promise.all([
      getSuspectedIncidents({ includeSynthetic, limit: 100 }),
      getIncidents({ limit: 100 }),
    ])
      .then(([suspectedRes, legacyRes]) => {
        if (active) {
          setSuspectedIncidents(suspectedRes);
          setIncidents(legacyRes);
        }
      })
      .catch((error) => { if (active) setLoadError(error.message || "Could not load incidents."); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, [includeSynthetic]);

  const filteredSuspected = useMemo(() => suspectedIncidents.filter((inc) => {
    const query = search.trim().toLowerCase();
    const matchesSearch = !query || [
      inc.incident_id,
      inc.session_id,
      inc.camera_id,
      inc.source_video,
      inc.worker_track_id,
      inc.violation_type,
    ].some((v) => String(v ?? "").toLowerCase().includes(query));
    return matchesSearch
      && (!violation || inc.violation_type === violation)
      && (!reviewFilter || inc.review_status === reviewFilter);
  }), [suspectedIncidents, search, violation, reviewFilter]);

  const filteredLegacy = useMemo(() => incidents.filter((incident) => {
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

  const activeList = activeTab === "suspected" ? filteredSuspected : filteredLegacy;
  const pageCount = Math.max(1, Math.ceil(activeList.length / pageSize));
  const pageRows = activeList.slice((page - 1) * pageSize, page * pageSize);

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

  async function handleReviewDecision(decision) {
    if (!selectedIncident?.incident_id) return;
    setSubmittingReview(true);
    try {
      const updated = await reviewSuspectedIncident(selectedIncident.incident_id, {
        decision,
        reviewedBy,
        reviewNotes,
      });
      setSuspectedIncidents((prev) =>
        prev.map((item) => (item.incident_id === updated.incident_id ? updated : item)),
      );
      setSelectedIncident(updated);
      notify(`Review saved: ${decision}`, "success");
    } catch (error) {
      notify(`Could not submit review: ${error.message}`, "error");
    } finally {
      setSubmittingReview(false);
    }
  }

  return (
    <>
      <PageHeading
        eyebrow="Event records & human review"
        title="Incident management"
        description="Review AI-suspected incidents requiring human decision alongside legacy incident records."
        actions={
          <div className="row" style={{ gap: 8 }}>
            <Button
              size="small"
              variant={activeTab === "suspected" ? "primary" : "secondary"}
              onClick={() => { setActiveTab("suspected"); resetPage(); }}
            >
              AI Suspected ({suspectedIncidents.length})
            </Button>
            <Button
              size="small"
              variant={activeTab === "legacy" ? "primary" : "secondary"}
              onClick={() => { setActiveTab("legacy"); resetPage(); }}
            >
              Legacy Records ({incidents.length})
            </Button>
            <Button variant="secondary" onClick={refreshAll} loading={loading}>
              <Icon name="refresh" size={15} /> Refresh
            </Button>
          </div>
        }
      />

      <Alert type="info" title="Human review required · Automatic confirmation disabled">
        EXP04 is a human-supervised prototype (<code>production_approved = false</code>, <code>automatic_alerts = false</code>). Closing an incident lifecycle does not confirm a violation; explicit human review is required.
      </Alert>

      {loadError && (
        <Alert type="danger" title="Incident service unavailable">
          {loadError} This page does not substitute sample records for live incident data.
        </Alert>
      )}

      <Card className="section-spacer">
        <div className="ui-card__body">
          <div className="filters">
            <label className="search-field">
              <span className="sr-only">Search incidents</span>
              <Icon name="search" size={15} />
              <input className="input" type="search" value={search} placeholder="Search ID, session, event, camera…" onChange={(event) => { setSearch(event.target.value); resetPage(); }} />
            </label>
            <label className="field">
              <span className="field__label">Violation type</span>
              <select className="select" value={violation} onChange={(event) => { setViolation(event.target.value); resetPage(); }}>
                <option value="">All violations</option>
                <option value="NO_HELMET">NO_HELMET</option>
                <option value="NO_VEST">NO_VEST</option>
              </select>
            </label>

            {activeTab === "suspected" ? (
              <>
                <label className="field">
                  <span className="field__label">Review status</span>
                  <select className="select" value={reviewFilter} onChange={(event) => { setReviewFilter(event.target.value); resetPage(); }}>
                    <option value="">All review statuses</option>
                    <option value="PENDING_REVIEW">PENDING_REVIEW</option>
                    <option value="CONFIRMED_VIOLATION">CONFIRMED_VIOLATION</option>
                    <option value="DISMISSED">DISMISSED</option>
                    <option value="INCONCLUSIVE">INCONCLUSIVE</option>
                  </select>
                </label>
                <label className="field" style={{ alignSelf: "end" }}>
                  <span className="row" style={{ gap: 6 }}>
                    <input type="checkbox" checked={includeSynthetic} onChange={(e) => { setIncludeSynthetic(e.target.checked); resetPage(); }} />
                    <span className="small-text">Include synthetic / mock test records</span>
                  </span>
                </label>
              </>
            ) : (
              <>
                <label className="field">
                  <span className="field__label">From</span>
                  <input className="input" type="date" value={fromDate} onChange={(event) => { setFromDate(event.target.value); resetPage(); }} />
                </label>
                <label className="field">
                  <span className="field__label">To</span>
                  <input className="input" type="date" value={toDate} onChange={(event) => { setToDate(event.target.value); resetPage(); }} />
                </label>
              </>
            )}

            <Badge variant="neutral">{activeList.length} matching</Badge>
          </div>
        </div>

        {loading ? (
          <div className="loading-state"><span className="loading-spinner" /> Loading incidents…</div>
        ) : !loadError && pageRows.length === 0 ? (
          <div className="empty-state">
            {activeList.length === 0 ? "No incident records are available for the selected filters." : "No incidents on this page."}
          </div>
        ) : activeTab === "suspected" ? (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Incident / Session</th><th>Source</th><th>Track (local)</th><th>Violation</th><th>Lifecycle</th><th>Review</th><th>Video Window</th><th>Evidence Ratio</th><th aria-label="Actions" />
                </tr>
              </thead>
              <tbody>
                {pageRows.map((inc) => (
                  <tr key={inc.incident_id}>
                    <td>
                      <div className="table-primary">{inc.incident_id}</div>
                      <div className="table-secondary">
                        {inc.session_id} · {inc.model_id} v{inc.model_version}
                        {inc.is_mock ? " · MOCK" : ""}
                        {inc.is_synthetic ? " · SYNTHETIC" : ""}
                      </div>
                    </td>
                    <td>{inc.camera_id || inc.source_video || "—"}</td>
                    <td>#{inc.worker_track_id}</td>
                    <td><Badge variant={inc.violation_type === "NO_HELMET" ? "danger" : "warning"}>{inc.violation_type}</Badge></td>
                    <td><Badge variant="neutral">{inc.lifecycle_status}</Badge></td>
                    <td><Badge variant={reviewBadgeVariant(inc.review_status)}>{inc.review_status}</Badge></td>
                    <td>
                      {inc.opened_at_seconds.toFixed(1)}s → {inc.closed_at_seconds != null ? `${inc.closed_at_seconds.toFixed(1)}s` : "OPEN"}
                      {inc.duration_seconds != null ? ` (${formatDuration(inc.duration_seconds)})` : ""}
                    </td>
                    <td>{inc.peak_negative_ratio != null ? inc.peak_negative_ratio.toFixed(3) : "—"}</td>
                    <td>
                      <div className="table-actions">
                        <button
                          className="icon-button"
                          type="button"
                          aria-label={`Review incident ${inc.incident_id}`}
                          onClick={() => {
                            setReviewNotes(inc.review_notes || "");
                            setReviewedBy(inc.reviewed_by || "safety_supervisor");
                            setSelectedIncident(inc);
                          }}
                        >
                          <Icon name="eye" size={15} />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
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
          <span className="muted small-text">Showing {activeList.length === 0 ? 0 : (page - 1) * pageSize + 1}–{Math.min(page * pageSize, activeList.length)} of {activeList.length}</span>
          <div className="pagination__controls">
            <Button variant="secondary" size="small" disabled={page <= 1} onClick={() => setPage((current) => current - 1)}>Previous</Button>
            <span className="small-text">Page {page} of {pageCount}</span>
            <Button variant="secondary" size="small" disabled={page >= pageCount} onClick={() => setPage((current) => current + 1)}>Next</Button>
          </div>
        </div>
      </Card>

      <Modal
        open={Boolean(selectedIncident)}
        onClose={() => !submittingReview && setSelectedIncident(null)}
        title={selectedIncident?.incident_id ? `Suspected Incident ${selectedIncident.incident_id}` : `Incident ${selectedIncident?.id ?? ""}`}
        size="large"
        footer={selectedIncident?.incident_id ? (
          <div className="row" style={{ flexWrap: "wrap", gap: 8, width: "100%", justifyContent: "space-between" }}>
            <div className="row" style={{ gap: 8 }}>
              <input
                className="input"
                style={{ width: 160 }}
                placeholder="Reviewer ID"
                value={reviewedBy}
                onChange={(e) => setReviewedBy(e.target.value)}
              />
              <input
                className="input"
                style={{ width: 220 }}
                placeholder="Review notes (optional)"
                value={reviewNotes}
                onChange={(e) => setReviewNotes(e.target.value)}
              />
            </div>
            <div className="row" style={{ gap: 8 }}>
              <Button variant="secondary" size="small" loading={submittingReview} onClick={() => handleReviewDecision("INCONCLUSIVE")}>Inconclusive</Button>
              <Button variant="secondary" size="small" loading={submittingReview} onClick={() => handleReviewDecision("DISMISSED")}>Dismiss</Button>
              <Button variant="danger" size="small" loading={submittingReview} onClick={() => handleReviewDecision("CONFIRMED_VIOLATION")}>Confirm Violation</Button>
            </div>
          </div>
        ) : undefined}
      >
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
