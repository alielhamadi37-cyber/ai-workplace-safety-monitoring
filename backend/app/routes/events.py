from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.ai_monitoring import IncidentLifecycleEvent, SuspectedIncident
from app.schemas.ai_monitoring import (
    EventIngestionResponse,
    HumanReviewStatus,
    IncidentLifecycleStatus,
    IncidentReviewRequest,
    IncomingLifecycleEvent,
    LifecycleEventResponse,
    SuspectedIncidentResponse,
)
from app.services.event_ingestion_service import (
    ingest_lifecycle_event,
    review_suspected_incident,
)

router = APIRouter(tags=["Lifecycle Events & Review"])


@router.post("/events/incidents", response_model=EventIngestionResponse, status_code=200)
def ingest_incident_event(
    payload: IncomingLifecycleEvent,
    db: Session = Depends(get_db),
):
    return ingest_lifecycle_event(db, payload)


@router.get("/events/incidents", response_model=list[LifecycleEventResponse])
def list_incident_events(
    session_id: Optional[str] = None,
    incident_id: Optional[str] = None,
    include_synthetic: bool = Query(default=False),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=200),
    db: Session = Depends(get_db),
):
    query = db.query(IncidentLifecycleEvent)
    if session_id:
        query = query.filter(IncidentLifecycleEvent.session_id == session_id)
    if incident_id:
        query = query.filter(IncidentLifecycleEvent.incident_id == incident_id)
    if not include_synthetic:
        query = query.filter(IncidentLifecycleEvent.is_synthetic.is_(False))

    return (
        query.order_by(IncidentLifecycleEvent.ingested_at.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )


@router.get("/suspected-incidents", response_model=list[SuspectedIncidentResponse])
def list_suspected_incidents(
    session_id: Optional[str] = None,
    camera_id: Optional[str] = None,
    lifecycle_status: Optional[IncidentLifecycleStatus] = None,
    review_status: Optional[HumanReviewStatus] = None,
    violation_type: Optional[str] = None,
    include_synthetic: bool = Query(default=True),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=200),
    db: Session = Depends(get_db),
):
    query = db.query(SuspectedIncident)
    if session_id:
        query = query.filter(SuspectedIncident.session_id == session_id)
    if camera_id:
        query = query.filter(SuspectedIncident.camera_id == camera_id)
    if lifecycle_status:
        query = query.filter(SuspectedIncident.lifecycle_status == lifecycle_status)
    if review_status:
        query = query.filter(SuspectedIncident.review_status == review_status)
    if violation_type:
        query = query.filter(SuspectedIncident.violation_type == violation_type.upper())
    if not include_synthetic:
        query = query.filter(SuspectedIncident.is_synthetic.is_(False))

    return (
        query.order_by(SuspectedIncident.created_at.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )


@router.get("/suspected-incidents/{incident_id}", response_model=SuspectedIncidentResponse)
def get_suspected_incident(incident_id: str, db: Session = Depends(get_db)):
    incident = (
        db.query(SuspectedIncident)
        .filter(SuspectedIncident.incident_id == incident_id)
        .first()
    )
    if incident is None:
        raise HTTPException(
            status_code=404,
            detail=f"Suspected incident '{incident_id}' not found.",
        )
    return incident


@router.post(
    "/suspected-incidents/{incident_id}/review",
    response_model=SuspectedIncidentResponse,
)
def submit_incident_review(
    incident_id: str,
    review: IncidentReviewRequest,
    db: Session = Depends(get_db),
):
    return review_suspected_incident(db, incident_id, review)
