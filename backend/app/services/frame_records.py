from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def _first(mapping: dict[str, Any], *keys: str) -> Any:
    for key in keys:
        if key in mapping and mapping[key] is not None:
            return mapping[key]
    return None


def _equipment_state(value: Any) -> str:
    if isinstance(value, dict):
        value = _first(value, "temporal_state", "state", "status", "decision")
    state = str(value or "UNKNOWN").upper().replace("-", "_")
    if state in {"PRESENT", "COMPLIANT", "DETECTED", "HELMET", "VEST"}:
        return "PRESENT"
    if state in {"ABSENT", "SUSPECTED_ABSENT", "NO_HELMET", "NO_VEST", "MISSING"}:
        return "SUSPECTED_ABSENT"
    return "UNKNOWN"


def observations_from_frame_records(records: Any) -> list[dict[str, Any]]:
    """Map EXP04 frame_records.json worker records to persisted frame observations."""
    if not isinstance(records, list):
        raise ValueError("frame_records.json must contain a JSON list.")
    observations: list[dict[str, Any]] = []
    for frame in records:
        if not isinstance(frame, dict):
            continue
        frame_index = _first(frame, "source_frame", "frame_index", "processed_frame")
        timestamp = _first(frame, "timestamp_seconds", "timestamp")
        workers = frame.get("workers") or []
        if not isinstance(workers, list):
            continue
        for worker in workers:
            if not isinstance(worker, dict):
                continue
            temporal_states = worker.get("temporal_ppe_states") or {}
            if not isinstance(temporal_states, dict):
                temporal_states = {}
            # EXP04's real records use nested temporal decisions.  Prefer them
            # over all legacy aliases so a raw spatial state can never turn an
            # explicitly temporal UNKNOWN into a fabricated equipment state.
            helmet = _first(worker, "temporal_helmet", "temporal_helmet_state", "helmet_temporal_state")
            if helmet is None:
                helmet = _first(temporal_states, "helmet")
            vest = _first(worker, "temporal_vest", "temporal_vest_state", "vest_temporal_state")
            if vest is None:
                vest = _first(temporal_states, "vest")
            overall = _first(worker, "temporal_overall_state", "temporal_worker_state", "temporal_state")
            if overall is None:
                overall = _first(temporal_states, "overall", "worker")
            overall_state = str(overall or "UNKNOWN").upper().replace("-", "_")
            if overall_state not in {"COMPLIANT", "UNKNOWN", "SUSPECTED_VIOLATION"}:
                overall_state = "UNKNOWN"
            bbox = _first(worker, "bbox", "box")
            if isinstance(bbox, (list, tuple)):
                bbox = {"xyxy": list(bbox)}
            observations.append({
                "frame_index": int(frame_index or 0),
                "timestamp_seconds": float(timestamp or 0.0),
                "worker_track_id": _first(worker, "worker_track_id", "track_id", "track_id_int"),
                "worker_state": overall_state,
                "helmet_state": _equipment_state(helmet),
                "vest_state": _equipment_state(vest),
                "person_confidence": _first(worker, "person_confidence", "confidence"),
                "helmet_confidence": _first(worker, "helmet_confidence"),
                "vest_confidence": _first(worker, "vest_confidence"),
                "bbox": bbox,
                "raw_observation": {"frame": frame, "worker": worker},
            })
    return observations


def load_frame_records(run_dir: str | Path) -> list[dict[str, Any]]:
    path = Path(run_dir) / "frame_records.json"
    if not path.is_file():
        raise ValueError("Pipeline output is missing frame_records.json.")
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError("Could not read pipeline frame_records.json.") from exc
    return observations_from_frame_records(payload)
