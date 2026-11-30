from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
)
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.database import Base


class ProcessingSession(Base):
    """Represents a video processing job and its AI inference session."""

    __tablename__ = "processing_sessions"

    session_id = Column(String(64), primary_key=True)
    job_id = Column(String(64), unique=True, nullable=False, index=True)
    camera_id = Column(String(64), nullable=True, index=True)
    source_video = Column(String(255), nullable=False)
    original_filename = Column(String(255), nullable=True)

    model_id = Column(String(64), nullable=False, default="EXP04")
    model_version = Column(String(32), nullable=False, default="1.0.0")
    model_sha256 = Column(String(64), nullable=True)
    config_sha256 = Column(String(64), nullable=True)

    inference_mode = Column(String(32), nullable=False, default="unavailable")
    is_mock = Column(Boolean, nullable=False, default=False)
    device_used = Column(String(32), nullable=True)

    status = Column(String(32), nullable=False, default="PENDING", index=True)
    processing_fps = Column(Float, nullable=False, default=5.0)

    started_at = Column(DateTime(timezone=True), nullable=True)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    summary_stats = Column(JSON, nullable=True)
    source_completion_status = Column(String(64), nullable=True)
    error_message = Column(Text, nullable=True)

    # Controlled relative references (never exposed raw to clients)
    input_artifact_relpath = Column(String(512), nullable=True)
    output_dir_relpath = Column(String(512), nullable=True)
    annotated_video_relpath = Column(String(512), nullable=True)
    artifact_references = Column(JSON, nullable=True)

    # Mandatory scientific/safety restrictions
    production_approved = Column(Boolean, nullable=False, default=False)
    human_review_required = Column(Boolean, nullable=False, default=True)
    automatic_alerts = Column(Boolean, nullable=False, default=False)
    automatic_confirmation = Column(Boolean, nullable=False, default=False)

    suspected_incidents = relationship(
        "SuspectedIncident",
        back_populates="session",
        cascade="all, delete-orphan",
    )
    lifecycle_events = relationship(
        "IncidentLifecycleEvent",
        back_populates="session",
        cascade="all, delete-orphan",
    )
    frame_observations = relationship(
        "FrameObservation",
        back_populates="session",
        cascade="all, delete-orphan",
    )


class SuspectedIncident(Base):
    """Represents a suspected PPE violation lifecycle record linked to one session."""

    __tablename__ = "suspected_incidents"
    __table_args__ = (
        Index("ix_suspected_incidents_session_track", "session_id", "worker_track_id"),
    )

    incident_id = Column(String(64), primary_key=True)
    session_id = Column(
        String(64),
        ForeignKey("processing_sessions.session_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    camera_id = Column(String(64), nullable=True, index=True)
    source_video = Column(String(255), nullable=True)

    model_id = Column(String(64), nullable=False, default="EXP04")
    model_version = Column(String(32), nullable=False, default="1.0.0")
    worker_track_id = Column(Integer, nullable=False)

    equipment_type = Column(String(32), nullable=False)
    violation_type = Column(String(32), nullable=False, index=True)
    raw_violation_type = Column(String(32), nullable=False)

    lifecycle_status = Column(String(32), nullable=False, default="OPEN", index=True)
    review_status = Column(String(32), nullable=False, default="PENDING_REVIEW", index=True)
    human_review_required = Column(Boolean, nullable=False, default=True)
    confirmed_violation = Column(Boolean, nullable=False, default=False)

    review_notes = Column(Text, nullable=True)
    reviewed_by = Column(String(100), nullable=True)
    reviewed_at = Column(DateTime(timezone=True), nullable=True)

    # Video-relative timestamps (seconds from video start), distinct from wall-clock time
    opened_at_seconds = Column(Float, nullable=False)
    closed_at_seconds = Column(Float, nullable=True)
    duration_seconds = Column(Float, nullable=True)
    closure_reason = Column(String(100), nullable=True)

    negative_observations = Column(Integer, nullable=False, default=1)
    # Temporal evidence ratio (not YOLO detection confidence)
    peak_negative_ratio = Column(Float, nullable=True)
    evidence_references = Column(JSON, nullable=True)

    is_synthetic = Column(Boolean, nullable=False, default=False, index=True)
    is_mock = Column(Boolean, nullable=False, default=False)

    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at = Column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    session = relationship("ProcessingSession", back_populates="suspected_incidents")
    events = relationship(
        "IncidentLifecycleEvent",
        back_populates="incident",
        cascade="all, delete-orphan",
    )


class IncidentLifecycleEvent(Base):
    """Stores immutable lifecycle events (INCIDENT_OPENED, INCIDENT_CLOSED) keyed by event_id."""

    __tablename__ = "incident_lifecycle_events"

    event_id = Column(String(100), primary_key=True)
    incident_id = Column(
        String(64),
        ForeignKey("suspected_incidents.incident_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    session_id = Column(
        String(64),
        ForeignKey("processing_sessions.session_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    schema_version = Column(String(32), nullable=False, default="1.0.0")
    event_type = Column(String(32), nullable=False, index=True)
    timestamp_seconds = Column(Float, nullable=False)
    payload = Column(JSON, nullable=False)

    is_synthetic = Column(Boolean, nullable=False, default=False, index=True)
    test_only = Column(Boolean, nullable=False, default=False, index=True)
    ingested_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    incident = relationship("SuspectedIncident", back_populates="events")
    session = relationship("ProcessingSession", back_populates="lifecycle_events")


class FrameObservation(Base):
    """Stores per-frame worker and PPE observations for paginated inspection."""

    __tablename__ = "frame_observations"
    __table_args__ = (
        Index("ix_frame_observations_session_frame", "session_id", "frame_index"),
    )

    id = Column(Integer, primary_key=True, autoincrement=True)
    session_id = Column(
        String(64),
        ForeignKey("processing_sessions.session_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    frame_index = Column(Integer, nullable=False, index=True)
    timestamp_seconds = Column(Float, nullable=False)
    worker_track_id = Column(Integer, nullable=True, index=True)

    worker_state = Column(String(32), nullable=False)
    helmet_state = Column(String(32), nullable=False)
    vest_state = Column(String(32), nullable=False)

    person_confidence = Column(Float, nullable=True)
    helmet_confidence = Column(Float, nullable=True)
    vest_confidence = Column(Float, nullable=True)
    bbox = Column(JSON, nullable=True)
    raw_observation = Column(JSON, nullable=True)

    session = relationship("ProcessingSession", back_populates="frame_observations")
