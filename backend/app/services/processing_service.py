from __future__ import annotations

import json
import math
import shutil
import subprocess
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
    if not math.isfinite(fps) or not math.isclose(fps, 5.0, rel_tol=0.0, abs_tol=1e-9):
        raise HTTPException(status_code=422, detail="EXP04 processing_fps is fixed at 5.0.")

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


_EVIDENCE_SUFFIXES = {".jpg", ".jpeg", ".png", ".webp", ".json", ".txt"}


def _copy_evidence_index(run_dir: Path, job_dir: Path, provided_index: Any = None) -> list[str]:
    index_path = run_dir / "evidence_index.json"
    if provided_index is None:
        if not index_path.is_file():
            return []
        try:
            provided_index = json.loads(index_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise InferenceExecutionError("Pipeline evidence index is invalid.") from exc
    copied: dict[str, str] = {}

    def visit(value: Any) -> Any:
        if isinstance(value, dict):
            return {key: visit(item) for key, item in value.items()}
        if isinstance(value, list):
            return [visit(item) for item in value]
        if not isinstance(value, str):
            return value
        candidate_value = Path(value)
        if candidate_value.is_absolute():
            try:
                relative = candidate_value.resolve().relative_to(run_dir.resolve())
            except ValueError:
                return None
        else:
            try:
                safe_candidate = resolve_safe_path(run_dir, value)
                relative = safe_candidate.relative_to(run_dir.resolve())
            except (HTTPException, ValueError):
                return value
        source = (run_dir / relative).resolve()
        if not source.is_file() or source.suffix.lower() not in _EVIDENCE_SUFFIXES:
            return value
        safe_relative = relative.as_posix()
        destination = (job_dir / "evidence" / relative).resolve()
        if not destination.is_relative_to(job_dir.resolve()):
            return None
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, destination)
        output_ref = f"evidence/{safe_relative}"
        copied[value] = output_ref
        return output_ref

    safe_index = visit(provided_index)
    job_dir.mkdir(parents=True, exist_ok=True)
    (job_dir / "evidence_index.json").write_text(json.dumps(safe_index, ensure_ascii=False, indent=2), encoding="utf-8")
    return sorted(set(copied.values()))


def _evidence_by_incident(job_dir: Path, job_id: str) -> dict[str, dict[str, Any]]:
    """Map incident_id -> controlled evidence image URLs from the published (safe) index."""
    index_path = job_dir / "evidence_index.json"
    if not index_path.is_file():
        return {}
    try:
        index = json.loads(index_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    entries = index if isinstance(index, list) else index.get("incidents", []) if isinstance(index, dict) else []
    base = f"/processing/jobs/{job_id}/evidence"
    mapping: dict[str, dict[str, Any]] = {}
    for entry in entries:
        if not isinstance(entry, dict) or not entry.get("incident_id"):
            continue
        refs: dict[str, Any] = {"evidence_timestamp_seconds": entry.get("timestamp_seconds")}
        for key, url_key in (("annotated_image", "annotated_image_url"), ("original_image", "original_image_url")):
            ref = entry.get(key)
            if isinstance(ref, str) and ref.startswith("evidence/"):
                refs[url_key] = f"{base}/{ref}"
        mapping[str(entry["incident_id"])] = refs
    return mapping


def _browser_compatible_video(source: Path, job_dir: Path, timeout_seconds: float = 900.0) -> Path:
    ffmpeg = shutil.which("ffmpeg")
    ffprobe = shutil.which("ffprobe")
    if source.suffix.lower() == ".mp4" and ffprobe:
        try:
            probe = subprocess.run(
                [
                    ffprobe, "-v", "error", "-select_streams", "v:0",
                    "-show_entries", "stream=codec_name,pix_fmt", "-of", "json",
                    str(source),
                ],
                capture_output=True,
                text=True,
                timeout=min(timeout_seconds, 30.0),
                check=False,
            )
            probe_data = json.loads(probe.stdout) if probe.returncode == 0 else {}
            streams = probe_data.get("streams", []) if isinstance(probe_data, dict) else []
            if streams and streams[0].get("codec_name") == "h264" and streams[0].get("pix_fmt") == "yuv420p":
                return source
        except (OSError, subprocess.TimeoutExpired, json.JSONDecodeError, AttributeError):
            pass
    if not ffmpeg:
        raise InferenceExecutionError(
            "FFmpeg is required to produce browser-compatible H.264 video."
        )
    target = job_dir / f"{source.stem}_browser_h264.mp4"
    try:
        completed = subprocess.run(
            [
                ffmpeg, "-nostdin", "-y", "-i", str(source), "-an",
                "-c:v", "libx264", "-pix_fmt", "yuv420p",
                "-movflags", "+faststart", str(target),
            ],
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        target.unlink(missing_ok=True)
        raise InferenceExecutionError("Could not produce browser-compatible H.264 video.") from exc
    if completed.returncode != 0 or not target.is_file() or target.stat().st_size == 0:
        target.unlink(missing_ok=True)
        raise InferenceExecutionError("Could not produce browser-compatible H.264 video.")
    return target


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

        job_out_dir = resolve_safe_path(output_base, session.job_id)
        job_out_dir.mkdir(parents=True, exist_ok=True)
        session_output_dir = resolve_safe_path(output_base, session.session_id)
        run_dir = Path(result.get("run_dir") or job_out_dir).resolve()
        authorized_run_roots = (job_out_dir.resolve(), session_output_dir.resolve())
        if not any(run_dir.is_relative_to(root) for root in authorized_run_roots):
            raise InferenceExecutionError("Pipeline output directory escaped the authorized job root.")
        evidence_refs = _copy_evidence_index(run_dir, job_out_dir, result.get("evidence_index"))

        annotated_relpath: Optional[str] = None
        raw_video_out = result.get("video_path")
        if raw_video_out:
            candidate = Path(raw_video_out).resolve()
            if not candidate.is_relative_to(run_dir) or not candidate.is_file():
                raise InferenceExecutionError("Annotated video is outside the authorized pipeline run directory.")
            controlled_video = job_out_dir / candidate.name
            if candidate != controlled_video:
                shutil.copy2(candidate, controlled_video)
            playable_video = (
                controlled_video
                if adapter.is_mock
                else _browser_compatible_video(
                    controlled_video, job_out_dir, cfg.ai_video_transcode_timeout_seconds
                )
            )
            annotated_relpath = playable_video.relative_to(output_base.resolve()).as_posix()

        # Store frame observations
        observations = result.get("observations") or []
        _store_observations(db, session.session_id, observations)

        evidence_map = _evidence_by_incident(job_out_dir, session.job_id)
        # Keep the package's session/event payload for traceability while mapping
        # every persisted record to this application's processing session.
        for raw_event in result.get("events") or []:
            original_event = dict(raw_event)
            original_incident = dict(original_event.get("incident") or {})
            pipeline_session_id = original_incident.get("session_id")
            event_model = coerce_raw_event_payload(
                original_event,
                fallback_session_id=session.session_id,
                fallback_source_video=session.source_video,
                fallback_camera_id=session.camera_id,
                application_session_id=session.session_id,
            )
            per_incident = evidence_map.get(event_model.incident.incident_id)
            if per_incident or event_model.incident.evidence_references is not None:
                event_model.incident.evidence_references = {
                    "job_id": session.job_id,
                    "index_url": f"/processing/jobs/{session.job_id}/evidence" if evidence_refs else None,
                    "annotated_video_url": f"/processing/jobs/{session.job_id}/video" if annotated_relpath else None,
                    "artifacts": evidence_refs,
                    **(per_incident or {}),
                }
            ingest_lifecycle_event(
                db,
                event_model,
                is_mock=adapter.is_mock,
                commit=False,
                original_payload={
                    "pipeline_session_id": pipeline_session_id,
                    "event": original_event,
                },
            )

        existing_meta = dict(session.summary_stats or {})
        model_summary = dict(result.get("summary") or {})
        if not adapter.is_mock and "source_complete" not in model_summary:
            raise InferenceExecutionError("EXP04 summary omitted source_complete.")
        model_summary["is_mock"] = bool(result.get("is_mock", adapter.is_mock))
        model_summary["inference_mode"] = result.get("inference_mode", adapter.mode_name)
        model_summary["latency_summary"] = result.get("latency_summary")
        model_summary["pipeline_session_ids"] = result.get("pipeline_session_ids", [])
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
            "evidence": f"/processing/jobs/{session.job_id}/evidence" if evidence_refs else None,
        }
        source_complete_value = model_summary.get("source_complete", True)
        if not isinstance(source_complete_value, bool):
            raise InferenceExecutionError("Pipeline summary source_complete must be a boolean.")
        source_complete = source_complete_value
        session.source_completion_status = "COMPLETED" if source_complete else "INCOMPLETE"
        session.status = "COMPLETED" if source_complete else "FAILED"
        if not source_complete:
            session.error_message = "Source video processing was incomplete; results require review."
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
