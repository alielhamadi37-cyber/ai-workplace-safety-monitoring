from datetime import datetime
from typing import Any, Literal, Optional
import math

from pydantic import BaseModel, ConfigDict, Field, model_validator

JobStatus = Literal["PENDING", "RUNNING", "COMPLETED", "FAILED"]
WorkerState = Literal["COMPLIANT", "UNKNOWN", "SUSPECTED_VIOLATION"]
EquipmentState = Literal["PRESENT", "UNKNOWN", "SUSPECTED_ABSENT"]
LifecycleEventType = Literal["INCIDENT_OPENED", "INCIDENT_CLOSED"]
IncidentLifecycleStatus = Literal["OPEN", "CLOSED"]
HumanReviewStatus = Literal[
    "PENDING_REVIEW",
    "CONFIRMED_VIOLATION",
    "DISMISSED",
    "INCONCLUSIVE",
]

VIOLATION_TYPE_MAP = {
    "no-helmet": "NO_HELMET",
    "no-vest": "NO_VEST",
    "NO_HELMET": "NO_HELMET",
    "NO_VEST": "NO_VEST",
}


def normalize_violation_type(value: str) -> str:
    normalized = VIOLATION_TYPE_MAP.get(value)
    if normalized is None:
        raise ValueError(f"Unsupported violation_type: {value!r}")
    return normalized


class SafetyPolicySchema(BaseModel):
    production_approved: bool = False
    human_review_required: bool = True
    automatic_alerts: bool = False
    automatic_confirmation: bool = False


class ModelInfoResponse(BaseModel):
    model_id: str
    model_version: str
    architecture: str
    package_installed: bool
    checkpoint_available: bool
    inference_enabled: bool
    real_inference_available: bool
    mock_inference_allowed: bool
    device_configured: str
    device_active: Optional[str] = None
    processing_fps: float
    inference_resolution: int
    expected_model_sha256: str
    expected_config_sha256: str
    class_mapping: dict[int, str]
    frozen_thresholds: dict[str, float]
    evaluation_metrics: dict[str, Any]
    safety_policy: SafetyPolicySchema
    package_dir_configured: str
    status_message: str


class ModelHealthResponse(BaseModel):
    ready: bool
    status: Literal["ready", "unavailable", "degraded", "mock_only"]
    package_installed: bool
    checkpoint_available: bool
    inference_enabled: bool
    worker_initialized: bool
    real_inference_available: bool
    mock_inference_allowed: bool
    device_active: Optional[str] = None
    reason: str
    safety_policy: SafetyPolicySchema


class ProcessingJobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    job_id: str
    session_id: str
    camera_id: Optional[str] = None
    source_video: str
    original_filename: Optional[str] = None
    model_id: str
    model_version: str
    model_sha256: Optional[str] = None
    config_sha256: Optional[str] = None
    inference_mode: str
    is_mock: bool
    device_used: Optional[str] = None
    status: JobStatus
    processing_fps: float
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    created_at: datetime
    summary_stats: Optional[dict[str, Any]] = None
    source_completion_status: Optional[str] = None
    error_message: Optional[str] = None
    annotated_video_available: bool = False
    annotated_video_url: Optional[str] = None
    artifact_references: Optional[dict[str, Any]] = None
    production_approved: bool = False
    human_review_required: bool = True
    automatic_alerts: bool = False
    automatic_confirmation: bool = False


class ProcessingSummaryResponse(BaseModel):
    job_id: str
    session_id: str
    status: JobStatus
    inference_mode: str
    is_mock: bool
    model_id: str
    model_version: str
    summary_stats: dict[str, Any]
    safety_policy: SafetyPolicySchema


class FrameObservationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    session_id: str
    frame_index: int
    timestamp_seconds: float
    worker_track_id: Optional[int] = None
    worker_state: WorkerState
    helmet_state: EquipmentState
    vest_state: EquipmentState
    person_confidence: Optional[float] = None
    helmet_confidence: Optional[float] = None
    vest_confidence: Optional[float] = None
    bbox: Optional[dict[str, Any]] = None


class PaginatedFramesResponse(BaseModel):
    job_id: str
    session_id: str
    total: int
    skip: int
    limit: int
    items: list[FrameObservationResponse]


class IncomingIncidentDetail(BaseModel):
    incident_id: str = Field(min_length=1, max_length=64)
    session_id: str = Field(min_length=1, max_length=64)
    source_video: Optional[str] = Field(default=None, max_length=255)
    camera_id: Optional[str] = Field(default=None, max_length=64)
    model_id: str = Field(default="EXP04", min_length=1, max_length=64)
    model_version: str = Field(default="1.0.0", min_length=1, max_length=32)
    track_id: int = Field(ge=0)
    equipment: Literal["helmet", "vest"]
    violation_type: str = Field(min_length=1, max_length=32)
    status: IncidentLifecycleStatus
    review_status: HumanReviewStatus = "PENDING_REVIEW"
    opened_at_seconds: float = Field(ge=0)
    closed_at_seconds: Optional[float] = Field(default=None, ge=0)
    duration_seconds: Optional[float] = Field(default=None, ge=0)
    closure_reason: Optional[str] = Field(default=None, max_length=100)
    negative_observations: int = Field(default=1, ge=1)
    peak_negative_ratio: Optional[float] = Field(default=None, ge=0, le=1)
    human_review_required: bool = True
    confirmed_violation: bool = False
    evidence_references: Optional[dict[str, Any]] = None

    @model_validator(mode="after")
    def validate_violation_and_safety(self):
        normalize_violation_type(self.violation_type)
        if not self.human_review_required:
            raise ValueError("human_review_required must remain true for EXP04 prototype.")
        if self.confirmed_violation:
            raise ValueError(
                "Pipeline events cannot auto-confirm violations; human review is required."
            )
        return self


class IncomingLifecycleEvent(BaseModel):
    schema_version: str = Field(default="1.0.0", min_length=1, max_length=32)
    event_id: str = Field(min_length=1, max_length=100)
    event_type: LifecycleEventType
    timestamp_seconds: float = Field(ge=0)
    incident: IncomingIncidentDetail
    human_review_required: bool = True
    automatic_alerts: bool = False
    synthetic: bool = False
    test_only: bool = False

    @model_validator(mode="after")
    def validate_event_constraints(self):
        if self.automatic_alerts:
            raise ValueError("automatic_alerts must remain false for EXP04 prototype.")
        if not self.human_review_required:
            raise ValueError("human_review_required must remain true.")
        if self.event_type == "INCIDENT_OPENED" and self.incident.status != "OPEN":
            raise ValueError("INCIDENT_OPENED event requires incident.status == 'OPEN'.")
        if self.event_type == "INCIDENT_CLOSED" and self.incident.status != "CLOSED":
            raise ValueError("INCIDENT_CLOSED event requires incident.status == 'CLOSED'.")
        if self.synthetic:
            self.test_only = True
        return self


class LifecycleEventResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    event_id: str
    incident_id: str
    session_id: str
    schema_version: str
    event_type: LifecycleEventType
    timestamp_seconds: float
    payload: dict[str, Any]
    is_synthetic: bool
    test_only: bool
    ingested_at: datetime


class SuspectedIncidentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    incident_id: str
    session_id: str
    camera_id: Optional[str] = None
    source_video: Optional[str] = None
    model_id: str
    model_version: str
    worker_track_id: int
    equipment_type: str
    violation_type: str
    raw_violation_type: str
    lifecycle_status: IncidentLifecycleStatus
    review_status: HumanReviewStatus
    human_review_required: bool
    confirmed_violation: bool
    review_notes: Optional[str] = None
    reviewed_by: Optional[str] = None
    reviewed_at: Optional[datetime] = None
    opened_at_seconds: float
    closed_at_seconds: Optional[float] = None
    duration_seconds: Optional[float] = None
    closure_reason: Optional[str] = None
    negative_observations: int
    peak_negative_ratio: Optional[float] = None
    evidence_references: Optional[dict[str, Any]] = None
    is_synthetic: bool
    is_mock: bool
    created_at: datetime
    updated_at: datetime


class IncidentReviewRequest(BaseModel):
    decision: Literal["CONFIRMED_VIOLATION", "DISMISSED", "INCONCLUSIVE"]
    reviewed_by: Optional[str] = Field(default="safety_reviewer", min_length=1, max_length=100)
    review_notes: Optional[str] = Field(default=None, max_length=1000)


class EventIngestionResponse(BaseModel):
    status: Literal["ingested", "duplicate"]
    event_id: str
    incident_id: str
    session_id: str
    lifecycle_status: IncidentLifecycleStatus
    is_synthetic: bool
    routed_to: Literal["production_review_queue", "synthetic_test_workflow"]
    incident: SuspectedIncidentResponse
