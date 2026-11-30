
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError

from app.database import get_db
from app.models.incident import Incident
from app.schemas.incident import IncidentCreate, IncidentResponse

router = APIRouter(prefix="/incidents", tags=["Incidents"])


@router.post("/", response_model=IncidentResponse, status_code=201)
def create_incident(
    incident_data: IncidentCreate,
    db: Session = Depends(get_db)
):
    incident = Incident(**incident_data.model_dump(exclude_none=True))

    db.add(incident)

    try:
        db.commit()
        db.refresh(incident)
        return incident

    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="An incident with this event_id already exists"
        )


@router.get("/", response_model=list[IncidentResponse])
def get_incidents(
    camera_id: str = None,
    violation_type: str = None,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=100),
    db: Session = Depends(get_db)
):
    query = db.query(Incident)

    if camera_id:
        query = query.filter(Incident.camera_id == camera_id)

    if violation_type:
        query = query.filter(
            Incident.violation_type == violation_type
        )

    incidents = (
        query
        .order_by(Incident.timestamp.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )

    return incidents


@router.get("/stats", tags=["Incidents Statistics"])
def get_incident_stats(db: Session = Depends(get_db)):

    total_incidents = db.query(Incident).count()

    no_helmet = db.query(Incident).filter(
        Incident.violation_type == "NO_HELMET"
    ).count()

    no_vest = db.query(Incident).filter(
        Incident.violation_type == "NO_VEST"
    ).count()

    camera_stats = (
        db.query(
            Incident.camera_id,
            func.count(Incident.id)
        )
        .group_by(Incident.camera_id)
        .all()
    )

    incidents_by_camera = {
        camera_id: count
        for camera_id, count in camera_stats
    }

    return {
        "total_incidents": total_incidents,
        "no_helmet": no_helmet,
        "no_vest": no_vest,
        "incidents_by_camera": incidents_by_camera
    }
@router.delete("/{incident_id}")
def delete_incident(
    incident_id: int,
    db: Session = Depends(get_db)
):
    incident = db.query(Incident).filter(
        Incident.id == incident_id
    ).first()

    if incident is None:
        raise HTTPException(
            status_code=404,
            detail="Incident not found"
        )

    db.delete(incident)
    db.commit()

    return {
        "message": "Incident deleted successfully",
        "incident_id": incident_id
    }
