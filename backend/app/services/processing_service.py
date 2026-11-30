from __future__ import annotations

import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from fastapi import HTTPException, UploadFile
from sqlalchemy.orm import Session, sessionmaker

from app.config import Settings, get_settings
from app.models.ai_monitoring import FrameObservation, ProcessingSession
from app.schemas.ai_monitoring import ProcessingJobResponse
from app.services.event_ingestion_service import (
    coerce_raw_event_payload,
    ingest_lifecycle_event,
)
from app.services.inference_service import (
    EXP04_MODEL_SPEC,
    InferenceExecutionError,
    InferenceService,
    InferenceUnavailableError,
    get_inference_service,
)
from app.services.video_validation import (
    resolve_safe_path,
    save_validated_upload,
    validate_video_file,
)


def to_job_response(session: ProcessingSession) -> ProcessingJobResponse:
    has_video = bool(session.annotated_video_relpath)
    return ProcessingJobResponse(
        job_id=session.job_id,
        session_id=session.session_id,
        camera_id=session.camera_id,
        source_video=session.source_video,
        original_filename=session.original_filename,
        model_id=session.model_id,
        model_version=session.model_version,
        model_sha256=session.model_sha256,
        config_sha256=session.config_sha256,
        inference_mode=session.inference_mode,
        is_mock=session.is_mock,
        device_used=session.device_used,
        status=session.status,
        processing_fps=session.processing_fps,
        started_at=session.started_at,
        completed_at=session.completed_at,
        created_at=session.created_at,
        summary_stats=session.summary_stats,
        source_completion_status=session.source_completion_status,
        error_message=session.error_message,
        annotated_video_available=has_video,
        annotated_video_url=(
            f"/processing/jobs/{session.job_id}/video" if has_video else None
        ),
        artifact_references=session.artifact_references,
        production_approved=session.production_approved,
        human_review_required=session.human_review_required,
        automatic_alerts=session.automatic_alerts,
        automatic_confirmation=session.automatic_confirmation,
    )


async def create_processing_job(
    db: Session,
    *,
    upload: UploadFile,
    camera_id: Optional[str],
    processing_fps: Optional[float],
    save_video: bool,
    inference_mode: str,
    settings: Optional[Settings] = None,
    inference_service: Optional[InferenceService] = None,
) -> ProcessingSession:
    """Validate upload & adapter readiness, then persist a PENDING ProcessingSession."""
    cfg = settings or get_settings()
    svc = inference_service or get_inference_service()

    fps = float(processing_fps if processing_fps is not None else cfg.ai_processing_fps)
    if fps <= 0 or fps > 60:
        raise HTTPException(
            status_code=422,
            detail="processing_fps must be between 0 (exclusive) and 60.",
        )

    # Resolve adapter before accepting the job so unavailable real inference fails fast (503).
    try:
        adapter = svc.resolve_adapter(inference_mode)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except InferenceUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc

    job_id = f"job-{uuid.uuid4().hex[:16]}"
    session_id = f"sess-{uuid.uuid4().hex[:16]}"

    upload_base = cfg.resolved_path(cfg.ai_upload_dir)
    job_upload_dir = (upload_base / job_id).resolve()

    video_path, safe_filename, size_bytes = await save_validated_upload(
        upload,
        job_upload_dir,
        cfg.ai_max_upload_mb,
    )

    try:
        video_meta = validate_video_file(video_path, cfg.ai_max_video_seconds)
    except HTTPException:
        shutil.rmtree(job_upload_dir, ignore_errors=True)
        raise

    rel_input = video_path.relative_to(upload_base.resolve()).as_posix()
    policy = cfg.safety_policy
    readiness = svc.check_filesystem_readiness()

    session = ProcessingSession(
        session_id=session_id,
        job_id=job_id,
        camera_id=camera_id.strip() if camera_id else None,
        source_video=safe_filename,
        original_filename=safe_filename,
        model_id=EXP04_MODEL_SPEC["model_id"],
        model_version=EXP04_MODEL_SPEC["model_version"],
        model_sha256=(
            EXP04_MODEL_SPEC["expected_model_sha256"]
            if readiness["checkpoint_available"]
            else None
        ),
        config_sha256=(
            EXP04_MODEL_SPEC["expected_config_sha256"]
            if readiness["package_installed"]
            else None
        ),
        inference_mode=adapter.mode_name,
        is_mock=adapter.is_mock,
        status="PENDING",
        processing_fps=fps,
        summary_stats={
            "upload_bytes": size_bytes,
            "video_metadata": video_meta,
            "save_video_requested": save_video,
        },
        input_artifact_relpath=rel_input,
        output_dir_relpath=job_id,
        production_approved=policy["production_approved"],
        human_review_required=policy["human_review_required"],
        automatic_alerts=policy["automatic_alerts"],
        automatic_confirmation=policy["automatic_confirmation"],
    )

    db.add(session)
    db.commit()
    db.refresh(session)
    return session


def _store_observations(
    db: Session,
    session_id: str,
    observations: list[dict[str, Any]],
) -> None:
    valid_worker_states = {"COMPLIANT", "UNKNOWN", "SUSPECTED_VIOLATION"}
    valid_equip_states = {"PRESENT", "UNKNOWN", "SUSPECTED_ABSENT"}

    rows: list[FrameObservation] = []
    for obs in observations:
        worker_state = str(obs.get("worker_state") or "UNKNOWN").upper()
        if worker_state not in valid_worker_states:
            worker_state = "UNKNOWN"
        helmet_state = str(obs.get("helmet_state") or "UNKNOWN").upper()
        if helmet_state not in valid_equip_states:
            helmet_state = "UNKNOWN"
        vest_state = str(obs.get("vest_state") or "UNKNOWN").upper()
        if vest_state not in valid_equip_states:
            vest_state = "UNKNOWN"

        rows.append(
            FrameObservation(
                session_id=session_id,
                frame_index=int(obs.get("frame_index", 0)),
                timestamp_seconds=float(obs.get("timestamp_seconds", 0.0)),
                worker_track_id=(
                    int(obs["worker_track_id"])
                    if obs.get("worker_track_id") is not None
                    else None
                ),
                worker_state=worker_state,
                helmet_state=helmet_state,
                vest_state=vest_state,
                person_confidence=obs.get("person_confidence"),
                helmet_confidence=obs.get("helmet_confidence"),
                vest_confidence=obs.get("vest_confidence"),
                bbox=obs.get("bbox"),
                raw_observation=obs,
            )
        )
    if rows:
        db.add_all(rows)
        db.flush()


def execute_processing_job(
    job_id: str,
    session_factory: sessionmaker,
    *,
    save_video: bool = True,
    settings: Optional[Settings] = None,
    inference_service: Optional[InferenceService] = None,
) -> None:
    """Run inference for a PENDING job in a worker thread without blocking the event loop."""
    cfg = settings or get_settings()
    svc = inference_service or get_inference_service()

    db = session_factory()
    try:
        session = (
            db.query(ProcessingSession)
            .filter(ProcessingSession.job_id == job_id)
            .first()
        )
        if session is None:
            return

        session.status = "RUNNING"
        session.started_at = datetime.now(timezone.utc)
        db.commit()

        upload_base = cfg.resolved_path(cfg.ai_upload_dir)
        output_base = cfg.resolved_path(cfg.ai_output_dir)
        output_base.mkdir(parents=True, exist_ok=True)

        if not session.input_artifact_relpath:
            raise InferenceExecutionError("Missing input video reference on session.")
        video_path = resolve_safe_path(upload_base, session.input_artifact_relpath)

        adapter = svc.resolve_adapter(session.inference_mode)
        result = adapter.process_video(
            video_path=video_path,
            session_id=session.session_id,
            camera_id=session.camera_id,
            source_video=session.source_video,
            processing_fps=session.processing_fps,
            save_video=save_video,
            output_dir=output_base,
        )

        # Safely register annotated video inside output_base without exposing local paths
        annotated_relpath: Optional[str] = None
        raw_video_out = result.get("video_path")
        if raw_video_out:
            candidate = Path(raw_video_out).resolve()
            resolved_out_base = output_base.resolve()
            if candidate.is_file():
                if candidate.is_relative_to(resolved_out_base):
                    annotated_relpath = candidate.relative_to(resolved_out_base).as_posix()
                else:
                    # Copy into controlled job directory if pipeline wrote elsewhere
                    job_out_dir = (resolved_out_base / session.job_id).resolve()
                    job_out_dir.mkdir(parents=True, exist_ok=True)
                    dest = job_out_dir / candidate.name
                    shutil.copy2(candidate, dest)
                    annotated_relpath = dest.relative_to(resolved_out_base).as_posix()

        # Store frame observations
        observations = result.get("observations") or []
        _store_observations(db, session.session_id, observations)

        # Ingest lifecycle events idempotently via the unified ingestion contract
        for raw_event in result.get("events") or []:
            event_model = coerce_raw_event_payload(
                raw_event,
                fallback_session_id=session.session_id,
                fallback_source_video=session.source_video,
                fallback_camera_id=session.camera_id,
            )
            ingest_lifecycle_event(db, event_model, is_mock=adapter.is_mock)

        # Refresh after event ingestion commits
        db.refresh(session)
        existing_meta = dict(session.summary_stats or {})
        model_summary = dict(result.get("summary") or {})
        model_summary["is_mock"] = bool(result.get("is_mock", adapter.is_mock))
        model_summary["inference_mode"] = result.get("inference_mode", adapter.mode_name)
        model_summary["latency_summary"] = result.get("latency_summary")
        if "video_metadata" in existing_meta:
            model_summary["video_metadata"] = existing_meta["video_metadata"]

        session.summary_stats = model_summary
        session.device_used = result.get("device_used")
        session.annotated_video_relpath = annotated_relpath
        session.artifact_references = {
            "annotated_video": (
                f"/processing/jobs/{session.job_id}/video"
                if annotated_relpath
                else None
            ),
            "events": f"/processing/jobs/{session.job_id}/events",
            "incidents": f"/processing/jobs/{session.job_id}/incidents",
            "frames": f"/processing/jobs/{session.job_id}/frames",
        }
        session.source_completion_status = "COMPLETED"
        session.status = "COMPLETED"
        session.completed_at = datetime.now(timezone.utc)
        db.commit()

    except (InferenceUnavailableError, InferenceExecutionError, Exception) as exc:
        db.rollback()
        session = (
            db.query(ProcessingSession)
            .filter(ProcessingSession.job_id == job_id)
            .first()
        )
        if session is not None:
            session.status = "FAILED"
            session.source_completion_status = "FAILED"
            session.error_message = str(exc)
            session.completed_at = datetime.now(timezone.utc)
            db.commit()
    finally:
        db.close()
