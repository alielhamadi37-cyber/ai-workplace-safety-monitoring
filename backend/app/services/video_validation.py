from pathlib import Path
from typing import Optional
import re
import shutil

from fastapi import HTTPException, UploadFile

ALLOWED_VIDEO_EXTENSIONS = {".mp4", ".avi", ".mov", ".mkv", ".webm"}
SAFE_FILENAME_RE = re.compile(r"[^A-Za-z0-9._-]+")


def sanitize_filename(filename: Optional[str]) -> str:
    """Return a safe basename without path traversal segments."""
    if not filename:
        raise HTTPException(status_code=400, detail="Missing video filename.")
    # Reject explicit traversal attempts
    if ".." in filename or "/" in filename or "\\" in filename:
        base = Path(filename.replace("\\", "/")).name
    else:
        base = filename
    cleaned = SAFE_FILENAME_RE.sub("_", base).strip("._")
    if not cleaned:
        raise HTTPException(status_code=400, detail="Invalid video filename.")
    ext = Path(cleaned).suffix.lower()
    if ext not in ALLOWED_VIDEO_EXTENSIONS:
        raise HTTPException(
            status_code=415,
            detail=(
                f"Unsupported video format '{ext or 'none'}'. "
                f"Allowed extensions: {', '.join(sorted(ALLOWED_VIDEO_EXTENSIONS))}"
            ),
        )
    return cleaned


def resolve_safe_path(base_dir: Path, relpath: str) -> Path:
    """Resolve relpath strictly within base_dir, raising 403/404 on traversal."""
    resolved_base = base_dir.resolve()
    candidate = (resolved_base / relpath).resolve()
    if not candidate.is_relative_to(resolved_base):
        raise HTTPException(status_code=403, detail="Invalid artifact reference.")
    return candidate


async def save_validated_upload(
    upload: UploadFile,
    job_upload_dir: Path,
    max_upload_mb: int,
) -> tuple[Path, str, int]:
    """Stream an UploadFile to job_upload_dir while enforcing extension and byte limit."""
    safe_name = sanitize_filename(upload.filename)
    ext = Path(safe_name).suffix.lower()
    job_upload_dir.mkdir(parents=True, exist_ok=True)
    target_path = (job_upload_dir / f"input{ext}").resolve()

    max_bytes = max_upload_mb * 1024 * 1024
    written = 0
    chunk_size = 1024 * 1024

    try:
        with target_path.open("wb") as handle:
            while True:
                chunk = await upload.read(chunk_size)
                if not chunk:
                    break
                written += len(chunk)
                if written > max_bytes:
                    raise HTTPException(
                        status_code=413,
                        detail=f"Video exceeds maximum allowed size of {max_upload_mb} MiB.",
                    )
                handle.write(chunk)
    except HTTPException:
        shutil.rmtree(job_upload_dir, ignore_errors=True)
        raise
    except Exception as exc:
        shutil.rmtree(job_upload_dir, ignore_errors=True)
        raise HTTPException(status_code=500, detail=f"Failed to store upload: {exc}") from exc

    if written == 0:
        shutil.rmtree(job_upload_dir, ignore_errors=True)
        raise HTTPException(status_code=400, detail="Uploaded video file is empty.")

    return target_path, safe_name, written


def validate_video_file(video_path: Path, max_duration_seconds: float) -> dict:
    """Verify video readability, frame availability, and duration using OpenCV when installed."""
    if not video_path.is_file():
        raise HTTPException(status_code=400, detail="Stored video file could not be found.")

    try:
        import cv2  # type: ignore
    except ImportError:
        return {
            "validated_with_opencv": False,
            "width": None,
            "height": None,
            "fps": None,
            "frame_count": None,
            "duration_seconds": None,
        }

    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        cap.release()
        raise HTTPException(
            status_code=422,
            detail="Uploaded file could not be opened as a readable video stream.",
        )

    try:
        fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
        frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 0)
        height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 0)
        ok, _ = cap.read()
        if not ok or width <= 0 or height <= 0:
            raise HTTPException(
                status_code=422,
                detail="Video stream contains no readable frames.",
            )

        duration_seconds: Optional[float] = None
        if fps > 0 and frame_count > 0:
            duration_seconds = round(frame_count / fps, 3)
            if duration_seconds > max_duration_seconds:
                raise HTTPException(
                    status_code=422,
                    detail=(
                        f"Video duration ({duration_seconds:.1f}s) exceeds maximum "
                        f"allowed duration ({max_duration_seconds:.1f}s)."
                    ),
                )

        return {
            "validated_with_opencv": True,
            "width": width,
            "height": height,
            "fps": round(fps, 3) if fps > 0 else None,
            "frame_count": frame_count if frame_count > 0 else None,
            "duration_seconds": duration_seconds,
        }
    finally:
        cap.release()
