from sqlalchemy.orm import Session

from app.models.incident import Incident
from app.schemas.incident import IncidentCreate


def create_incident(db: Session, incident_data: IncidentCreate):
    existing_incident = (
        db.query(Incident)
        .filter(Incident.event_id == incident_data.event_id)
        .first()
    )

    if existing_incident:
        return existing_incident

    incident = Incident(**incident_data.model_dump(exclude_unset=True))

    try:
        db.add(incident)
        db.commit()
        db.refresh(incident)
        return incident

    except Exception:
        db.rollback()
        raise
