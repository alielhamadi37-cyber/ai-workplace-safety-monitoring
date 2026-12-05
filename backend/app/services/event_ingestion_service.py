from datetime import datetime, timezone
from typing import Any

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models.ai_monitoring import (
    IncidentLifecycleEvent,
    ProcessingSession,
    SuspectedIncident,
)
from app.schemas.ai_monitoring import (
    EventIngestionResponse,
    IncidentReviewRequest,
    IncomingLifecycleEvent,
    SuspectedIncidentResponse,
    normalize_violation_type,
)


def ingest_lifecycle_event(
    db: Session,
    event_data: IncomingLifecycleEvent,
    *,
    is_mock: bool = False,
    commit: bool = True,
    original_payload: dict[str, Any] | None = None,
) -> EventIngestionResponse:
    """Ingest INCIDENT_OPENED or INCIDENT_CLOSED idempotently with session isolation."""
    settings = get_settings()
    policy = settings.safety_policy
    inc = event_data.incident
    is_synthetic = bool(event_data.synthetic or event_data.test_only)
    routed_to = (
        "synthetic_test_workflow" if is_synthetic else "production_review_queue"
    )

    # 1. Idempotency by event_id
    existing_event = (
        db.query(IncidentLifecycleEvent)
        .filter(IncidentLifecycleEvent.event_id == event_data.event_id)
        .first()
    )
    if existing_event is not None:
        existing_incident = (
            db.query(SuspectedIncident)
            .filter(SuspectedIncident.incident_id == existing_event.incident_id)
            .first()
        )
        if existing_incident is None:
            raise HTTPException(
                status_code=500,
                detail="Stored event references a missing suspected incident.",
            )
        return EventIngestionResponse(
            status="duplicate",
            event_id=existing_event.event_id,
            incident_id=existing_incident.incident_id,
            session_id=existing_incident.session_id,
            lifecycle_status=existing_incident.lifecycle_status,
            is_synthetic=existing_event.is_synthetic,
            routed_to=(
                "synthetic_test_workflow"
                if existing_event.is_synthetic
                else "production_review_queue"
            ),
            incident=SuspectedIncidentResponse.model_validate(existing_incident),
        )

    normalized_violation = normalize_violation_type(inc.violation_type)
    raw_payload = original_payload if original_payload is not None else event_data.model_dump(mode="json")

    if event_data.event_type == "INCIDENT_OPENED":
        existing_inc = (
            db.query(SuspectedIncident)
            .filter(SuspectedIncident.incident_id == inc.incident_id)
            .first()
        )
        if existing_inc is not None:
            if existing_inc.session_id != inc.session_id:
                raise HTTPException(
                    status_code=409,
                    detail=(
                        f"Session isolation violation: incident_id '{inc.incident_id}' "
                        f"already belongs to session '{existing_inc.session_id}'."
                    ),
                )
            raise HTTPException(
                status_code=409,
                detail=f"Incident '{inc.incident_id}' has already been opened.",
            )

        # Ensure parent ProcessingSession exists for external/synthetic ingestion
        session = (
            db.query(ProcessingSession)
            .filter(ProcessingSession.session_id == inc.session_id)
            .first()
        )
        if session is None:
            session = ProcessingSession(
                session_id=inc.session_id,
                job_id=f"ingest-{inc.session_id}",
                camera_id=inc.camera_id,
                source_video=inc.source_video or "external-event-stream",
                model_id=inc.model_id,
                model_version=inc.model_version,
                inference_mode="synthetic" if is_synthetic else "external",
                is_mock=is_mock,
                status="COMPLETED",
                processing_fps=settings.ai_processing_fps,
                production_approved=policy["production_approved"],
                human_review_required=policy["human_review_required"],
                automatic_alerts=policy["automatic_alerts"],
                automatic_confirmation=policy["automatic_confirmation"],
            )
            db.add(session)
            db.flush()

        suspected = SuspectedIncident(
            incident_id=inc.incident_id,
            session_id=inc.session_id,
            camera_id=inc.camera_id or session.camera_id,
            source_video=inc.source_video or session.source_video,
            model_id=inc.model_id,
            model_version=inc.model_version,
            worker_track_id=inc.track_id,
            equipment_type=inc.equipment,
            violation_type=normalized_violation,
            raw_violation_type=inc.violation_type,
            lifecycle_status="OPEN",
            review_status="PENDING_REVIEW",
            human_review_required=True,
            confirmed_violation=False,
            opened_at_seconds=inc.opened_at_seconds,
            closed_at_seconds=None,
            duration_seconds=inc.duration_seconds,
            negative_observations=inc.negative_observations,
            peak_negative_ratio=inc.peak_negative_ratio,
            evidence_references=inc.evidence_references,
            is_synthetic=is_synthetic,
            is_mock=is_mock or session.is_mock,
        )
        db.add(suspected)
        db.flush()

    else:  # INCIDENT_CLOSED
        suspected = (
            db.query(SuspectedIncident)
            .filter(SuspectedIncident.incident_id == inc.incident_id)
            .first()
        )
        if suspected is None:
            raise HTTPException(
                status_code=404,
                detail=f"Cannot close unknown incident_id '{inc.incident_id}'.",
            )
        if suspected.session_id != inc.session_id:
            raise HTTPException(
                status_code=409,
                detail=(
                    f"Session isolation violation: incident '{inc.incident_id}' belongs "
                    f"to session '{suspected.session_id}', not '{inc.session_id}'."
                ),
            )

        suspected.lifecycle_status = "CLOSED"
        suspected.closed_at_seconds = (
            inc.closed_at_seconds
            if inc.closed_at_seconds is not None
            else event_data.timestamp_seconds
        )
        if inc.duration_seconds is not None:
            suspected.duration_seconds = inc.duration_seconds
        elif suspected.closed_at_seconds is not None:
            suspected.duration_seconds = max(
                0.0,
                round(suspected.closed_at_seconds - suspected.opened_at_seconds, 3),
            )
        suspected.closure_reason = inc.closure_reason or "CLOSED_BY_PIPELINE"
        suspected.negative_observations = max(
            suspected.negative_observations,
            inc.negative_observations,
        )
        if inc.peak_negative_ratio is not None:
            if suspected.peak_negative_ratio is None:
                suspected.peak_negative_ratio = inc.peak_negative_ratio
            else:
                suspected.peak_negative_ratio = max(
                    suspected.peak_negative_ratio,
                    inc.peak_negative_ratio,
                )
        if inc.evidence_references:
            suspected.evidence_references = inc.evidence_references

        # Closing an incident NEVER automatically confirms a violation.
        suspected.human_review_required = True
        if suspected.review_status == "PENDING_REVIEW":
            suspected.confirmed_violation = False

    lifecycle_event = IncidentLifecycleEvent(
        event_id=event_data.event_id,
        incident_id=suspected.incident_id,
        session_id=suspected.session_id,
        schema_version=event_data.schema_version,
        event_type=event_data.event_type,
        timestamp_seconds=event_data.timestamp_seconds,
        payload=raw_payload,
        is_synthetic=is_synthetic,
        test_only=bool(event_data.test_only or is_synthetic),
    )
    db.add(lifecycle_event)
    if commit:
        db.commit()
        db.refresh(suspected)
    else:
        db.flush()

    return EventIngestionResponse(
        status="ingested",
        event_id=event_data.event_id,
        incident_id=suspected.incident_id,
        session_id=suspected.session_id,
        lifecycle_status=suspected.lifecycle_status,
        is_synthetic=is_synthetic,
        routed_to=routed_to,
        incident=SuspectedIncidentResponse.model_validate(suspected),
    )


def review_suspected_incident(
    db: Session,
    incident_id: str,
    review: IncidentReviewRequest,
) -> SuspectedIncident:
    """Apply an explicit human review decision to a suspected incident."""
    suspected = (
        db.query(SuspectedIncident)
        .filter(SuspectedIncident.incident_id == incident_id)
        .first()
    )
    if suspected is None:
        raise HTTPException(
            status_code=404,
            detail=f"Suspected incident '{incident_id}' not found.",
        )

    suspected.review_status = review.decision
    suspected.confirmed_violation = review.decision == "CONFIRMED_VIOLATION"
    suspected.reviewed_by = review.reviewed_by
    suspected.review_notes = review.review_notes
    suspected.reviewed_at = datetime.now(timezone.utc)

    db.commit()
    db.refresh(suspected)
    return suspected


def coerce_raw_event_payload(
    raw_event: dict[str, Any],
    *,
    fallback_session_id: str,
    fallback_source_video: str,
    fallback_camera_id: str | None,
    application_session_id: str | None = None,
) -> IncomingLifecycleEvent:
    """Normalize pipeline event payloads into IncomingLifecycleEvent."""
    payload = dict(raw_event)
    incident_block = dict(payload.get("incident") or {})
    incident_block.setdefault("session_id", fallback_session_id)
    if application_session_id is not None:
        incident_block["session_id"] = application_session_id
    incident_block.setdefault("source_video", fallback_source_video)
    if fallback_camera_id and not incident_block.get("camera_id"):
        incident_block["camera_id"] = fallback_camera_id
    payload["incident"] = incident_block
    return IncomingLifecycleEvent.model_validate(payload)
