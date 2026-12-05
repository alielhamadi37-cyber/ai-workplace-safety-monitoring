import json
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session, sessionmaker

from app.config import Settings, get_settings
from app.database import get_db
from app.models.ai_monitoring import (
    FrameObservation,
    IncidentLifecycleEvent,
    ProcessingSession,
    SuspectedIncident,
)
from app.schemas.ai_monitoring import (
    FrameObservationResponse,
    JobStatus,
    LifecycleEventResponse,
    PaginatedFramesResponse,
    ProcessingJobResponse,
    ProcessingSummaryResponse,
    SafetyPolicySchema,
    SuspectedIncidentResponse,
)
from app.services.inference_service import InferenceService, get_inference_service
from app.services.processing_service import (
    create_processing_job,
    execute_processing_job,
    to_job_response,
)
from app.services.video_validation import resolve_safe_path

router = APIRouter(prefix="/processing", tags=["Video Processing"])


def _get_session_or_404(db: Session, job_id: str) -> ProcessingSession:
    session = (
        db.query(ProcessingSession)
        .filter(ProcessingSession.job_id == job_id)
        .first()
    )
    if session is None:
        raise HTTPException(status_code=404, detail=f"Processing job '{job_id}' not found.")
    return session


@router.post("/jobs", response_model=ProcessingJobResponse, status_code=202)
async def submit_processing_job(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    camera_id: Optional[str] = Form(default=None),
    processing_fps: Optional[float] = Form(default=None),
    save_video: bool = Form(default=True),
    inference_mode: str = Form(default="auto"),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
    inference_service: InferenceService = Depends(get_inference_service),
):
    session = await create_processing_job(
        db,
        upload=file,
        camera_id=camera_id,
        processing_fps=processing_fps,
        save_video=save_video,
        inference_mode=inference_mode,
        settings=settings,
        inference_service=inference_service,
    )

    session_factory = sessionmaker(
        autocommit=False,
        autoflush=False,
        bind=db.get_bind(),
    )
    background_tasks.add_task(
        execute_processing_job,
        session.job_id,
        session_factory,
        save_video=save_video,
        settings=settings,
        inference_service=inference_service,
    )
    return to_job_response(session)


@router.get("/jobs", response_model=list[ProcessingJobResponse])
def list_processing_jobs(
    status: Optional[JobStatus] = None,
    camera_id: Optional[str] = None,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=100),
    db: Session = Depends(get_db),
):
    query = db.query(ProcessingSession)
    if status:
        query = query.filter(ProcessingSession.status == status)
    if camera_id:
        query = query.filter(ProcessingSession.camera_id == camera_id)

    sessions = (
        query.order_by(ProcessingSession.created_at.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )
    return [to_job_response(item) for item in sessions]


@router.get("/jobs/{job_id}", response_model=ProcessingJobResponse)
def get_processing_job(job_id: str, db: Session = Depends(get_db)):
    session = _get_session_or_404(db, job_id)
    return to_job_response(session)


@router.get("/jobs/{job_id}/summary", response_model=ProcessingSummaryResponse)
def get_processing_job_summary(
    job_id: str,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    session = _get_session_or_404(db, job_id)
    return ProcessingSummaryResponse(
        job_id=session.job_id,
        session_id=session.session_id,
        status=session.status,
        inference_mode=session.inference_mode,
        is_mock=session.is_mock,
        model_id=session.model_id,
        model_version=session.model_version,
        summary_stats=session.summary_stats or {},
        safety_policy=SafetyPolicySchema(**settings.safety_policy),
    )


@router.get("/jobs/{job_id}/video")
def download_annotated_video(
    job_id: str,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    session = _get_session_or_404(db, job_id)
    if session.status != "COMPLETED":
        raise HTTPException(
            status_code=409,
            detail=f"Annotated video is unavailable while job status is '{session.status}'.",
        )
    if not session.annotated_video_relpath:
        raise HTTPException(
            status_code=404,
            detail="No annotated video was generated for this processing job.",
        )

    output_base = settings.resolved_path(settings.ai_output_dir)
    video_path = resolve_safe_path(output_base, session.annotated_video_relpath)
    if not video_path.is_file():
        raise HTTPException(
            status_code=404,
            detail="Annotated video artifact could not be found.",
        )

    return FileResponse(
        path=str(video_path),
        media_type="video/mp4",
        filename=f"{session.job_id}_annotated{video_path.suffix}",
    )


@router.get("/jobs/{job_id}/evidence")
def get_processing_job_evidence_index(
    job_id: str,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    session = _get_session_or_404(db, job_id)
    job_dir = resolve_safe_path(settings.resolved_path(settings.ai_output_dir), session.job_id)
    index_path = resolve_safe_path(job_dir, "evidence_index.json")
    if not index_path.is_file():
        raise HTTPException(status_code=404, detail="Evidence index is unavailable.")
    return FileResponse(index_path, media_type="application/json", filename=f"{job_id}_evidence_index.json")


@router.get("/jobs/{job_id}/evidence/{artifact_path:path}")
def download_processing_job_evidence(
    job_id: str,
    artifact_path: str,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
):
    session = _get_session_or_404(db, job_id)
    job_dir = resolve_safe_path(settings.resolved_path(settings.ai_output_dir), session.job_id)
    index_path = resolve_safe_path(job_dir, "evidence_index.json")
    if not index_path.is_file():
        raise HTTPException(status_code=404, detail="Evidence index is unavailable.")
    try:
        index = json.loads(index_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=500, detail="Stored evidence index is invalid.") from exc

    allowed: set[str] = set()
    def collect(value):
        if isinstance(value, dict):
            for item in value.values():
                collect(item)
        elif isinstance(value, list):
            for item in value:
                collect(item)
        elif isinstance(value, str) and value.startswith("evidence/"):
            allowed.add(value)
    collect(index)
    requested = f"evidence/{artifact_path}" if not artifact_path.startswith("evidence/") else artifact_path
    if requested not in allowed:
        raise HTTPException(status_code=404, detail="Evidence artifact is not indexed for this job.")
    artifact = resolve_safe_path(job_dir, requested)
    if not artifact.is_file():
        raise HTTPException(status_code=404, detail="Evidence artifact could not be found.")
    return FileResponse(artifact, filename=artifact.name)


@router.get("/jobs/{job_id}/events", response_model=list[LifecycleEventResponse])
def get_processing_job_events(
    job_id: str,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=200),
    db: Session = Depends(get_db),
):
    session = _get_session_or_404(db, job_id)
    events = (
        db.query(IncidentLifecycleEvent)
        .filter(IncidentLifecycleEvent.session_id == session.session_id)
        .order_by(IncidentLifecycleEvent.timestamp_seconds.asc())
        .offset(skip)
        .limit(limit)
        .all()
    )
    return events


@router.get("/jobs/{job_id}/incidents", response_model=list[SuspectedIncidentResponse])
def get_processing_job_incidents(
    job_id: str,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=200),
    db: Session = Depends(get_db),
):
    session = _get_session_or_404(db, job_id)
    incidents = (
        db.query(SuspectedIncident)
        .filter(SuspectedIncident.session_id == session.session_id)
        .order_by(SuspectedIncident.opened_at_seconds.asc())
        .offset(skip)
        .limit(limit)
        .all()
    )
    return incidents


@router.get("/jobs/{job_id}/frames", response_model=PaginatedFramesResponse)
def get_processing_job_frames(
    job_id: str,
    worker_state: Optional[str] = None,
    track_id: Optional[int] = None,
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
):
    session = _get_session_or_404(db, job_id)
    query = db.query(FrameObservation).filter(
        FrameObservation.session_id == session.session_id
    )
    if worker_state:
        query = query.filter(FrameObservation.worker_state == worker_state.upper())
    if track_id is not None:
        query = query.filter(FrameObservation.worker_track_id == track_id)

    total = query.count()
    items = (
        query.order_by(
            FrameObservation.frame_index.asc(),
            FrameObservation.id.asc(),
        )
        .offset(skip)
        .limit(limit)
        .all()
    )
    return PaginatedFramesResponse(
        job_id=session.job_id,
        session_id=session.session_id,
        total=total,
        skip=skip,
        limit=limit,
        items=[FrameObservationResponse.model_validate(item) for item in items],
    )
