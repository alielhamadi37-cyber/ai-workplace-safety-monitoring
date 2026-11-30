"""Isolated persistent inference worker for computer_vision_v1.0.0.

Runs as a dedicated child process with PYTHONPATH restricted to the
configured AI_PACKAGE_DIR so ``from computer_vision import PPEPipeline``
never collides with the repository's legacy ``computer_vision`` folder.

Protocol: JSON-lines over stdin -> stdout. Diagnostic logs go to stderr.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any


def _sanitize_sys_path(package_root: Path) -> None:
    """Remove repository root entries and put package_root first on sys.path."""
    resolved_pkg = str(package_root.resolve())
    repo_root = str(Path(__file__).resolve().parents[3])
    cleaned = [
        entry
        for entry in sys.path
        if entry and os.path.abspath(entry) != repo_root
    ]
    if resolved_pkg not in cleaned:
        cleaned.insert(0, resolved_pkg)
    sys.path[:] = cleaned


def _to_json_compatible(value: Any) -> Any:
    """Convert Path, DataFrame, numpy, and nested values into JSON-safe objects."""
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, dict):
        return {str(k): _to_json_compatible(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_to_json_compatible(item) for item in value]
    # pandas.DataFrame support without hard-importing pandas globally
    if hasattr(value, "to_dict") and callable(value.to_dict):
        try:
            return _to_json_compatible(value.to_dict(orient="records"))
        except TypeError:
            return _to_json_compatible(value.to_dict())
    # numpy scalar/array support
    if hasattr(value, "tolist") and callable(value.tolist):
        return _to_json_compatible(value.tolist())
    if hasattr(value, "item") and callable(value.item):
        return _to_json_compatible(value.item())
    return str(value)


def _summarize_latency(latency_records: Any) -> dict[str, Any]:
    if not isinstance(latency_records, list) or not latency_records:
        return {"records_count": 0}
    return {
        "records_count": len(latency_records),
        "sample": latency_records[:5],
    }


def main() -> int:
    if len(sys.argv) < 4:
        sys.stderr.write(
            "Usage: inference_worker.py <package_root> <device> <base_output_dir>\n"
        )
        return 2

    package_root = Path(sys.argv[1]).resolve()
    device = sys.argv[2]
    base_output_dir = Path(sys.argv[3]).resolve()
    base_output_dir.mkdir(parents=True, exist_ok=True)

    _sanitize_sys_path(package_root)

    try:
        from computer_vision import PPEPipeline  # type: ignore
    except Exception as exc:  # pragma: no cover - executed only when real pkg missing/broken
        sys.stdout.write(
            json.dumps({"type": "startup_error", "error": f"Import failed: {exc}"}) + "\n"
        )
        sys.stdout.flush()
        return 1

    try:
        pipeline = PPEPipeline(
            package_root=str(package_root),
            device=device,
            output_dir=str(base_output_dir),
        )
        model_info = _to_json_compatible(pipeline.model_info())
    except Exception as exc:  # pragma: no cover
        sys.stdout.write(
            json.dumps({"type": "startup_error", "error": f"Pipeline init failed: {exc}"})
            + "\n"
        )
        sys.stdout.flush()
        return 1

    sys.stdout.write(json.dumps({"type": "ready", "model_info": model_info}) + "\n")
    sys.stdout.flush()

    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError as exc:
            sys.stdout.write(
                json.dumps({"ok": False, "error": f"Invalid JSON request: {exc}"}) + "\n"
            )
            sys.stdout.flush()
            continue

        cmd = req.get("cmd")
        if cmd == "shutdown":
            sys.stdout.write(json.dumps({"ok": True, "shutdown": True}) + "\n")
            sys.stdout.flush()
            break
        if cmd == "ping":
            sys.stdout.write(json.dumps({"ok": True, "pong": True}) + "\n")
            sys.stdout.flush()
            continue
        if cmd == "model_info":
            try:
                info = _to_json_compatible(pipeline.model_info())
                sys.stdout.write(json.dumps({"ok": True, "model_info": info}) + "\n")
            except Exception as exc:
                sys.stdout.write(json.dumps({"ok": False, "error": str(exc)}) + "\n")
            sys.stdout.flush()
            continue
        if cmd == "process_video":
            try:
                video_path = req["video_path"]
                processing_fps = float(req.get("processing_fps", 5.0))
                save_video = bool(req.get("save_video", True))
                result = pipeline.process_video(
                    video_path=video_path,
                    processing_fps=processing_fps,
                    save_video=save_video,
                )
                latency_records = _to_json_compatible(result.get("latency_df"))
                payload = {
                    "ok": True,
                    "result": {
                        "summary": _to_json_compatible(result.get("summary") or {}),
                        "run_dir": _to_json_compatible(result.get("run_dir")),
                        "video_path": _to_json_compatible(result.get("video_path")),
                        "latency_summary": _summarize_latency(latency_records),
                        "incidents": _to_json_compatible(result.get("incidents") or []),
                        "events": _to_json_compatible(result.get("events") or []),
                        "observations": _to_json_compatible(result.get("observations") or []),
                    },
                }
                sys.stdout.write(json.dumps(payload) + "\n")
            except Exception as exc:
                sys.stdout.write(json.dumps({"ok": False, "error": str(exc)}) + "\n")
            sys.stdout.flush()
            continue

        sys.stdout.write(json.dumps({"ok": False, "error": f"Unknown command: {cmd}"}) + "\n")
        sys.stdout.flush()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
