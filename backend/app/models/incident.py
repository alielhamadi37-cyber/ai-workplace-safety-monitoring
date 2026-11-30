from sqlalchemy import Column, Integer, String, Float, DateTime
from sqlalchemy.sql import func

from app.database import Base


class Incident(Base):
    __tablename__ = "incidents"

    id = Column(Integer, primary_key=True, index=True)

    event_id = Column(String(100), unique=True, nullable=False, index=True)
    camera_id = Column(String(50), nullable=False)
    worker_track_id = Column(Integer, nullable=True)

    violation_type = Column(String(30), nullable=False)
    confidence = Column(Float, nullable=False)
    duration_seconds = Column(Float, nullable=False, default=0)

    timestamp = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )

    image_path = Column(String(255), nullable=True)
