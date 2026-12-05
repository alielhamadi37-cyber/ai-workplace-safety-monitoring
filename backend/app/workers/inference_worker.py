"""JSON-lines inference worker with stdout reserved for protocol responses."""
from __future__ import annotations

import json
import math
import os
import importlib.util
import sys
from contextlib import redirect_stdout
from pathlib import Path
from typing import Any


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


def main() -> int:
    if len(sys.argv) < 5:
        sys.stderr.write("Usage: inference_worker.py <package_root> <device> <output_dir> <model_path>\n")
        return 2

    package_root = Path(sys.argv[1]).resolve()
    device = sys.argv[2]
    base_output_dir = Path(sys.argv[3]).resolve()
    model_path = Path(sys.argv[4]).resolve()
    base_output_dir.mkdir(parents=True, exist_ok=True)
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
            request_session = str(request.get("session_id") or "unassigned")
            processing_fps = float(request.get("processing_fps", 5.0))
            if not math.isfinite(processing_fps) or not math.isclose(
                processing_fps, 5.0, rel_tol=0.0, abs_tol=1e-9
            ):
                raise ValueError("EXP04 processing_fps is fixed at 5.0.")
            job_output_dir = base_output_dir / request_session
            job_output_dir.mkdir(parents=True, exist_ok=True)
            if hasattr(pipeline, "output_dir"):
                pipeline.output_dir = job_output_dir
            with redirect_stdout(sys.stderr):
                result = pipeline.process_video(
                    video_path=request["video_path"],
                    processing_fps=processing_fps,
                    save_video=bool(request.get("save_video", True)),
                )
            run_dir = Path(result["run_dir"])
            if not run_dir.is_absolute():
                run_dir = job_output_dir / run_dir
            frame_records_path = Path(__file__).resolve().parents[1] / "services" / "frame_records.py"
            spec = importlib.util.spec_from_file_location("exp04_frame_records", frame_records_path)
            if spec is None or spec.loader is None:
                raise RuntimeError("Frame-record adapter is unavailable.")
            frame_records = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(frame_records)
            observations = result.get("observations")
            if observations is None:
                observations = frame_records.load_frame_records(run_dir)
            latency = _to_json_compatible(result.get("latency_df"))
            latency_records = latency if isinstance(latency, list) else []
            summary = _to_json_compatible(result.get("summary") or {})
            events = _to_json_compatible(result.get("events") or [])
            pipeline_session_ids = {
                str(summary[key]) for key in ("session_id", "pipeline_session_id") if summary.get(key)
            }
            pipeline_session_ids.update(
                str(event["incident"]["session_id"])
                for event in events
                if isinstance(event, dict) and isinstance(event.get("incident"), dict)
                and event["incident"].get("session_id")
            )
            evidence_index_path = run_dir / "evidence_index.json"
            evidence_index = None
            if evidence_index_path.is_file():
                evidence_index = json.loads(evidence_index_path.read_text(encoding="utf-8"))
            response = {
                "summary": summary,
                "run_dir": str(run_dir),
                "video_path": _to_json_compatible(result.get("video_path")),
                "latency_summary": {"records_count": len(latency_records), "sample": latency_records[:5]},
                "incidents": _to_json_compatible(result.get("incidents") or []),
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
