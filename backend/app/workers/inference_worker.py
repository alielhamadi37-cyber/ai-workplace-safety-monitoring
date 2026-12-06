"""JSON-lines inference worker with stdout reserved for protocol responses."""
from __future__ import annotations

import importlib.util
import json
import math
import os
import re
import shutil
import stat
import sys
import uuid
from contextlib import redirect_stdout
from pathlib import Path
from typing import Any, Optional

STAGING_DIR_NAME = ".exp04-worker-staging"
_SESSION_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,127}$")
_VIDEO_SUFFIXES = {".mp4", ".avi", ".mov", ".mkv", ".webm"}
_FILE_ATTRIBUTE_REPARSE_POINT = 0x400


class PublicationError(RuntimeError):
    """Raised when a pipeline run cannot be safely published."""


def _sanitize_sys_path(package_root: Path) -> None:
    resolved_pkg = str(package_root.resolve())
    repo_root = str(Path(__file__).resolve().parents[3])
    cleaned = [entry for entry in sys.path if entry and os.path.abspath(entry) != repo_root]
    if resolved_pkg not in cleaned:
        cleaned.insert(0, resolved_pkg)
    sys.path[:] = cleaned


def _to_json_compatible(value: Any) -> Any:
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, dict):
        return {str(k): _to_json_compatible(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_to_json_compatible(item) for item in value]
    if hasattr(value, "to_dict") and callable(value.to_dict):
        try:
            return _to_json_compatible(value.to_dict(orient="records"))
        except TypeError:
            return _to_json_compatible(value.to_dict())
    if hasattr(value, "tolist") and callable(value.tolist):
        return _to_json_compatible(value.tolist())
    if hasattr(value, "item") and callable(value.item):
        return _to_json_compatible(value.item())
    return str(value)


def _write_protocol(payload: dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(payload, allow_nan=False) + "\n")
    sys.stdout.flush()


def _is_within(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except ValueError:
        return False


# --------------------------------------------------------------------------
# Filesystem safety helpers
# --------------------------------------------------------------------------

def _is_link_or_reparse(path: Path) -> bool:
    """True for symlinks, Windows junctions and any other reparse point."""
    try:
        st = os.lstat(path)
    except OSError:
        return True
    if stat.S_ISLNK(st.st_mode):
        return True
    attrs = getattr(st, "st_file_attributes", 0)
    if attrs & _FILE_ATTRIBUTE_REPARSE_POINT:
        return True
    is_junction = getattr(os.path, "isjunction", None)
    return bool(is_junction and is_junction(path))


def validate_session_id(value: Any) -> str:
    session = str(value or "")
    if not _SESSION_ID_RE.fullmatch(session) or session == STAGING_DIR_NAME:
        raise PublicationError("Invalid application session identifier.")
    return session


def assert_roots_disjoint(staging_root: Path, publish_root: Path) -> None:
    s, p = staging_root.resolve(), publish_root.resolve()
    if s == p or _is_within(s, p) or _is_within(p, s):
        raise PublicationError("Worker staging and application session roots overlap.")


def assert_safe_tree(root: Path) -> None:
    """Reject links/reparse points anywhere in the tree; require regular files."""
    if _is_link_or_reparse(root) or not root.is_dir():
        raise PublicationError("Run directory is not a plain directory.")
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        for name in list(dirnames) + list(filenames):
            entry = Path(dirpath) / name
            if _is_link_or_reparse(entry):
                raise PublicationError("Run contains a symbolic link or reparse point.")
            mode = os.lstat(entry).st_mode
            if name in filenames and not stat.S_ISREG(mode):
                raise PublicationError("Run contains a non-regular file.")


def validate_run_dir(run_dir: Path, staging_root: Path, video_stem: str, pipeline_session_id: str, before_runs: set[Path]) -> Path:
    staging = staging_root.resolve()
    if not run_dir.is_absolute():
        run_dir = staging / run_dir
    # Check every component below the staging root before resolving.
    try:
        rel = Path(os.path.abspath(run_dir)).relative_to(staging)
    except ValueError as exc:
        raise PublicationError("Pipeline returned an unauthorized output directory.") from exc
    current = staging
    for part in rel.parts:
        current = current / part
        if _is_link_or_reparse(current):
            raise PublicationError("Pipeline output path contains a link or reparse point.")
    resolved = run_dir.resolve()
    if not resolved.is_dir() or not _is_within(resolved, staging) or resolved == staging:
        raise PublicationError("Pipeline returned an unauthorized output directory.")
    if resolved in before_runs:
        raise PublicationError("Pipeline returned an unrelated or previously generated output directory.")
    if not pipeline_session_id or resolved.name != pipeline_session_id:
        raise PublicationError("Pipeline run directory does not match its returned session identifier.")
    parent = resolved.parent
    if parent != staging and not (parent.name == video_stem and parent.parent == staging):
        raise PublicationError("Pipeline run directory does not match the input video.")
    return resolved


def validate_video(video_path: Any, run_dir: Path, required: bool) -> Optional[Path]:
    if video_path is None:
        if required:
            raise PublicationError("Annotated video was requested but not produced.")
        return None
    candidate = Path(video_path)
    if not candidate.is_absolute():
        candidate = run_dir / candidate
    if _is_link_or_reparse(candidate):
        raise PublicationError("Annotated video is a link or reparse point.")
    candidate = candidate.resolve()
    if not _is_within(candidate, run_dir) or not candidate.is_file():
        raise PublicationError("Pipeline returned a video outside its run directory.")
    if candidate.suffix.lower() not in _VIDEO_SUFFIXES:
        raise PublicationError("Annotated video has an unsupported format.")
    return candidate.relative_to(run_dir)


def relativize_evidence(value: Any, original_run_dir: Path) -> Any:
    """Rewrite absolute references into the staging run as run-relative paths.

    Relative references are kept verbatim; absolute references outside the run
    are kept so the processing service can reject them.
    """
    if isinstance(value, dict):
        return {k: relativize_evidence(v, original_run_dir) for k, v in value.items()}
    if isinstance(value, list):
        return [relativize_evidence(v, original_run_dir) for v in value]
    if isinstance(value, str):
        candidate = Path(value)
        if candidate.is_absolute():
            try:
                return Path(os.path.abspath(candidate)).relative_to(original_run_dir).as_posix()
            except ValueError:
                return value
    return value


def publish_run(run_dir: Path, staging_root: Path, publish_root: Path, pipeline_session_id: str) -> Path:
    """Move a validated staging run into the application session root.

    Uses a same-volume rename (no copy of large videos) into a temporary
    sibling, re-validates it, then renames to the final name.  On any failure
    the temporary directory is removed; nothing outside it is touched.
    """
    assert_roots_disjoint(staging_root, publish_root)
    if not _is_within(run_dir, staging_root):
        raise PublicationError("Refusing to publish outside the staging root.")
    assert_safe_tree(run_dir)
    publish_root.mkdir(parents=True, exist_ok=True)
    if _is_link_or_reparse(publish_root):
        raise PublicationError("Application session root is a link or reparse point.")
    final_dir = publish_root / pipeline_session_id
    if final_dir.exists() or os.path.lexists(final_dir):
        raise PublicationError("Application session output already contains this pipeline run.")
    temp_dir = publish_root / f".publishing-{pipeline_session_id}-{uuid.uuid4().hex[:8]}"
    try:
        try:
            os.replace(run_dir, temp_dir)
        except OSError:
            # Different volume: fall back to copy, then remove the exact staging run.
            shutil.copytree(run_dir, temp_dir, symlinks=True)
            remove_staging_run(run_dir, staging_root)
        assert_safe_tree(temp_dir)
        os.rename(temp_dir, final_dir)
    except Exception:
        if os.path.lexists(temp_dir) and _is_within(temp_dir, publish_root):
            shutil.rmtree(temp_dir, ignore_errors=True)
        raise
    return final_dir.resolve()


def remove_staging_run(run_dir: Path, staging_root: Path) -> None:
    """Delete exactly one worker-owned staging run, never anything else."""
    staging = staging_root.resolve()
    if not os.path.lexists(run_dir):
        # Already moved by same-volume publication; only tidy an empty parent.
        parent = Path(os.path.abspath(run_dir)).parent
        if parent != staging and _is_within(parent, staging) and not _is_link_or_reparse(parent):
            try:
                parent.rmdir()
            except OSError:
                pass
        return
    if _is_link_or_reparse(run_dir):
        raise PublicationError("Refusing to delete a linked staging path.")
    target = run_dir.resolve()
    if target == staging or not _is_within(target, staging):
        raise PublicationError("Refusing to delete outside the staging root.")
    shutil.rmtree(target)
    parent = target.parent
    if parent != staging and _is_within(parent, staging):
        try:
            parent.rmdir()  # only removes the per-video folder if now empty
        except OSError:
            pass


def _load_frame_records_module():
    path = Path(__file__).resolve().parents[1] / "services" / "frame_records.py"
    spec = importlib.util.spec_from_file_location("exp04_frame_records", path)
    if spec is None or spec.loader is None:
        raise RuntimeError("Frame-record adapter is unavailable.")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def main() -> int:
    if len(sys.argv) < 5:
        sys.stderr.write("Usage: inference_worker.py <package_root> <device> <output_dir> <model_path>\n")
        return 2

    package_root = Path(sys.argv[1]).resolve()
    device = sys.argv[2]
    base_output_dir = Path(sys.argv[3]).resolve()  # worker-owned staging root
    model_path = Path(sys.argv[4]).resolve()
    base_output_dir.mkdir(parents=True, exist_ok=True)
    application_root = base_output_dir.parent
    _sanitize_sys_path(package_root)

    try:
        with redirect_stdout(sys.stderr):
            from computer_vision import PPEPipeline  # type: ignore
            pipeline = PPEPipeline(
                package_root=str(package_root),
                model_path=str(model_path),
                device=device,
                output_dir=str(base_output_dir),
            )
            model_info = _to_json_compatible(pipeline.model_info())
    except Exception as exc:
        sys.stderr.write(f"EXP04 worker startup failed: {exc}\n")
        _write_protocol({"type": "startup_error", "error": "EXP04 worker initialization failed."})
        return 1

    _write_protocol({"type": "ready", "model_info": model_info})
    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        try:
            request = json.loads(line)
        except json.JSONDecodeError:
            _write_protocol({"ok": False, "error": "Invalid JSON request."})
            continue

        command = request.get("cmd")
        if command == "shutdown":
            _write_protocol({"ok": True, "shutdown": True})
            break
        if command == "ping":
            _write_protocol({"ok": True, "pong": True})
            continue
        if command == "model_info":
            try:
                with redirect_stdout(sys.stderr):
                    info = _to_json_compatible(pipeline.model_info())
                _write_protocol({"ok": True, "model_info": info})
            except Exception as exc:
                sys.stderr.write(f"EXP04 model_info failed: {exc}\n")
                _write_protocol({"ok": False, "error": "Model metadata retrieval failed."})
            continue
        if command != "process_video":
            _write_protocol({"ok": False, "error": "Unknown worker command."})
            continue

        try:
            request_session = validate_session_id(request.get("session_id"))
            publish_root = application_root / request_session
            assert_roots_disjoint(base_output_dir, publish_root)
            processing_fps = float(request.get("processing_fps", 5.0))
            if not math.isfinite(processing_fps) or not math.isclose(
                processing_fps, 5.0, rel_tol=0.0, abs_tol=1e-9
            ):
                raise ValueError("EXP04 processing_fps is fixed at 5.0.")
            save_video = bool(request.get("save_video", True))
            video_stem = Path(str(request["video_path"])).stem
            # PPEPipeline captured its output root at construction; never mutate it.
            before_runs = {p.resolve() for p in base_output_dir.rglob("*") if p.is_dir()}
            with redirect_stdout(sys.stderr):
                result = pipeline.process_video(
                    video_path=request["video_path"],
                    processing_fps=processing_fps,
                    save_video=save_video,
                )
            summary = _to_json_compatible(result.get("summary") or {})
            pipeline_session_id = str(summary.get("session_id") or "")
            original_run_dir = validate_run_dir(
                Path(result["run_dir"]), base_output_dir, video_stem, pipeline_session_id, before_runs
            )
            video_rel = validate_video(result.get("video_path"), original_run_dir, required=save_video)
            index_path = original_run_dir / "evidence_index.json"
            evidence_index = None
            if os.path.lexists(index_path):
                if _is_link_or_reparse(index_path) or not index_path.is_file():
                    raise PublicationError("Evidence index is not a regular file.")
                evidence_index = relativize_evidence(
                    json.loads(index_path.read_text(encoding="utf-8")), original_run_dir
                )
            events = _to_json_compatible(result.get("events") or [])
            incidents = _to_json_compatible(result.get("incidents") or [])
            latency = _to_json_compatible(result.get("latency_df"))
            latency_records = latency if isinstance(latency, list) else []

            run_dir = publish_run(original_run_dir, base_output_dir, publish_root, pipeline_session_id)
            try:
                observations = result.get("observations")
                if observations is None:
                    observations = _load_frame_records_module().load_frame_records(run_dir)
            except Exception:
                if _is_within(run_dir, publish_root):
                    shutil.rmtree(run_dir, ignore_errors=True)
                raise
            # Same-volume publication already removed the staging run; this
            # covers the copy fallback and is a no-op otherwise.
            remove_staging_run(original_run_dir, base_output_dir)

            video_path = str(run_dir / video_rel) if video_rel is not None else None
            pipeline_session_ids = {
                str(summary[key]) for key in ("session_id", "pipeline_session_id") if summary.get(key)
            }
            pipeline_session_ids.update(
                str(event["incident"]["session_id"])
                for event in events
                if isinstance(event, dict) and isinstance(event.get("incident"), dict)
                and event["incident"].get("session_id")
            )
            response = {
                "summary": summary,
                "run_dir": str(run_dir),
                "video_path": video_path,
                "latency_summary": {"records_count": len(latency_records), "sample": latency_records[:5]},
                "incidents": incidents,
                "events": events,
                "observations": _to_json_compatible(observations or []),
                "pipeline_session_ids": sorted(pipeline_session_ids),
                "evidence_index": evidence_index,
            }
            _write_protocol({"ok": True, "result": response})
        except Exception as exc:
            sys.stderr.write(f"EXP04 process_video failed: {exc}\n")
            _write_protocol({"ok": False, "error": "Video inference failed."})

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
