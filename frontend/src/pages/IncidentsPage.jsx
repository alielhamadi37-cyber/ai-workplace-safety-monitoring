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
import { getSuspectedIncidents, reviewSuspectedIncident } from "../services/incidentService";
import { formatDate } from "../utils/format";
import { humanize } from "../utils/labels";

const pageSize = 10;

function reviewBadgeVariant(status) {
  if (status === "CONFIRMED_VIOLATION") return "danger";
  if (status === "DISMISSED") return "success";
  if (status === "INCONCLUSIVE") return "neutral";
  return "warning";
}

function loadIncidents() {
  return getSuspectedIncidents({ includeSynthetic: false, limit: 100 });
}

function IncidentsPage() {
  const notify = useToast();
  const [suspectedIncidents, setSuspectedIncidents] = useState([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState("");
  const [search, setSearch] = useState("");
  const [violation, setViolation] = useState("");
  const [reviewFilter, setReviewFilter] = useState("");
  const [page, setPage] = useState(1);
  const [selectedIncident, setSelectedIncident] = useState(null);

  const [reviewNotes, setReviewNotes] = useState("");
  const [reviewedBy, setReviewedBy] = useState("safety_supervisor");
  const [submittingReview, setSubmittingReview] = useState(false);

  async function refreshAll() {
    setLoading(true);
    setLoadError("");
    try {
      setSuspectedIncidents(await loadIncidents());
    } catch (error) {
      setLoadError(error.message || "Could not load incidents.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    let active = true;
    loadIncidents()
      .then((records) => { if (active) setSuspectedIncidents(records); })
      .catch((error) => { if (active) setLoadError(error.message || "Could not load incidents."); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, []);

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

  const activeList = filteredSuspected;
  const pageCount = Math.max(1, Math.ceil(activeList.length / pageSize));
  const pageRows = activeList.slice((page - 1) * pageSize, page * pageSize);

  function resetPage() {
    setPage(1);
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
      notify(`Review saved: ${humanize(decision)}.`, "success");
    } catch (error) {
      notify(`Could not submit review: ${error.message}`, "error");
    } finally {
      setSubmittingReview(false);
    }
  }

  return (
    <>
      <PageHeading
        title="Incidents"
        description="The model suggests, a person decides. Review each suspected incident below."
        actions={(
          <Button variant="secondary" onClick={refreshAll} loading={loading}>
            <Icon name="refresh" size={16} /> Refresh
          </Button>
        )}
      />

      {loadError && (
        <Alert type="danger" title="Incident service unavailable">
          {loadError}
        </Alert>
      )}

      <Card>
        <div className="ui-card__body">
          <div className="filters">
            <label className="search-field">
              <span className="sr-only">Search incidents</span>
              <Icon name="search" size={15} />
              <input className="input" type="search" value={search} placeholder="Search ID, camera, worker…" onChange={(event) => { setSearch(event.target.value); resetPage(); }} />
            </label>
            <label className="field">
              <span className="field__label">Violation type</span>
              <select className="select" value={violation} onChange={(event) => { setViolation(event.target.value); resetPage(); }}>
                <option value="">All violations</option>
                <option value="NO_HELMET">No hard hat</option>
                <option value="NO_VEST">No vest</option>
              </select>
            </label>

            <label className="field">
              <span className="field__label">Review status</span>
              <select className="select" value={reviewFilter} onChange={(event) => { setReviewFilter(event.target.value); resetPage(); }}>
                <option value="">All statuses</option>
                <option value="PENDING_REVIEW">Pending review</option>
                <option value="CONFIRMED_VIOLATION">Confirmed</option>
                <option value="DISMISSED">Dismissed</option>
                <option value="INCONCLUSIVE">Inconclusive</option>
              </select>
            </label>

            <span className="muted filters__count">{activeList.length} incidents</span>
          </div>
        </div>

        {loading ? (
          <div className="loading-state"><span className="loading-spinner" /> Loading incidents…</div>
        ) : !loadError && pageRows.length === 0 ? (
          <div className="empty-state">
            {activeList.length === 0 ? "No incident records are available for the selected filters." : "No incidents on this page."}
          </div>
        ) : (
          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Incident</th><th>Camera</th><th>Worker</th><th>Violation</th><th>Status</th><th>In video</th><th>Evidence</th><th>Detected</th><th aria-label="Actions" />
                </tr>
              </thead>
              <tbody>
                {pageRows.map((inc) => (
                  <tr key={inc.incident_id}>
                    <td><div className="table-primary">{inc.incident_id}</div></td>
                    <td>{inc.camera_id || inc.source_video || "—"}</td>
                    <td className="num">#{inc.worker_track_id}</td>
                    <td><Badge variant={inc.violation_type === "NO_HELMET" ? "danger" : "warning"}>{humanize(inc.violation_type)}</Badge></td>
                    <td><Badge variant={reviewBadgeVariant(inc.review_status)}>{humanize(inc.review_status)}</Badge></td>
                    <td className="num">
                      {inc.opened_at_seconds.toFixed(1)}s → {inc.closed_at_seconds != null ? `${inc.closed_at_seconds.toFixed(1)}s` : "open"}
                    </td>
                    <td className="num">{inc.peak_negative_ratio != null ? inc.peak_negative_ratio.toFixed(2) : "—"}</td>
                    <td className="muted">{formatDate(inc.created_at)}</td>
                    <td>
                      <Button
                        size="small"
                        variant="secondary"
                        aria-label={`Review incident ${inc.incident_id}`}
                        onClick={() => {
                          setReviewNotes(inc.review_notes || "");
                          setReviewedBy(inc.reviewed_by || "safety_supervisor");
                          setSelectedIncident(inc);
                        }}
                      >
                        Review
                      </Button>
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
        title={`${humanize(selectedIncident?.violation_type)} · worker #${selectedIncident?.worker_track_id ?? "?"}`}
        size="large"
        footer={selectedIncident ? (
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
              <Button variant="primary" size="small" loading={submittingReview} onClick={() => handleReviewDecision("CONFIRMED_VIOLATION")}>Confirm violation</Button>
            </div>
          </div>
        ) : undefined}
      >
        <IncidentDetails incident={selectedIncident} />
      </Modal>
    </>
  );
}

export default IncidentsPage;
