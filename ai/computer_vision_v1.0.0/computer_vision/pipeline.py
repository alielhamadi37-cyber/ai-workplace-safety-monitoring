"""Standalone computer vision pipeline orchestration."""

from pathlib import Path
from collections import Counter
from copy import deepcopy
from uuid import uuid4

import hashlib
import json
import time

import cv2
import pandas as pd

from ultralytics.trackers.byte_tracker import BYTETracker
from ultralytics.utils import IterableSimpleNamespace

from .tracker import update_worker_tracks
from .temporal_verifier import TemporalPPEVerifier
from .incident_manager import IncidentManager
from .visualization import draw_temporal_workers


def build_video_processor(
    configuration,
    detector,
    associator,
    device,
    output_dir
):

    VIDEO_CONFIG = deepcopy(
        configuration.video_config
    )

    TRACKER_CONFIG = deepcopy(
        configuration.tracker_config
    )

    ASSOCIATION_CONFIG = deepcopy(
        configuration.association_config
    )

    TEMPORAL_CONFIG = deepcopy(
        configuration.temporal_config
    )

    INCIDENT_CONFIG = deepcopy(
        configuration.incident_config
    )

    DEVICE = device

    model_hash = configuration.model_sha256

    config_hash = configuration.configuration_sha256

    UNIFIED_DIR = Path(output_dir).resolve()

    UNIFIED_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    detect_frame = detector

    process_worker_association = (
        associator.process_worker_association
    )

    def run_unified_pipeline(
        video_path,
        processing_fps=5.0,
        save_video=True
    ):

        video_path = Path(video_path)

        assert video_path.is_file()
        assert processing_fps > 0

        # ----------------------------------------
        # 1. Initialize source video
        # ----------------------------------------

        cap = cv2.VideoCapture(str(video_path))

        assert cap.isOpened(), video_path

        fps = float(cap.get(cv2.CAP_PROP_FPS))

        frame_count = int(
            cap.get(cv2.CAP_PROP_FRAME_COUNT)
        )

        width = int(
            cap.get(cv2.CAP_PROP_FRAME_WIDTH)
        )

        height = int(
            cap.get(cv2.CAP_PROP_FRAME_HEIGHT)
        )

        if fps <= 0 or width <= 0 or height <= 0:

            cap.release()

            raise ValueError("Invalid video metadata.")

        target_fps = min(processing_fps, fps)

        duration = frame_count / fps

        # ----------------------------------------
        # 2. Create isolated session
        # ----------------------------------------

        source_hash = hashlib.sha256(
            video_path.read_bytes()
        ).hexdigest()

        session_config = {
            "source_video_sha256": source_hash,

            "model_sha256": model_hash,

            "configuration_sha256": config_hash,

            "processing_fps": target_fps,

            "video_config": VIDEO_CONFIG,

            "tracker_config": TRACKER_CONFIG,

            "association_config": ASSOCIATION_CONFIG,

            "temporal_config": TEMPORAL_CONFIG,

            "incident_config": INCIDENT_CONFIG
        }

        configuration_id = hashlib.sha256(
            json.dumps(
                session_config,
                sort_keys=True
            ).encode()
        ).hexdigest()[:24]

        session_id = (
            configuration_id
            + "-"
            + uuid4().hex[:8]
        )

        run_dir = (
            UNIFIED_DIR
            / video_path.stem
            / session_id
        )

        run_dir.mkdir(
            parents=True,
            exist_ok=False
        )

        evidence_dir = run_dir / "evidence"

        evidence_dir.mkdir()

        # ----------------------------------------
        # 3. Initialize independent components
        # ----------------------------------------

        local_tracker = BYTETracker(
            args=IterableSimpleNamespace(
                **TRACKER_CONFIG
            )
        )

        local_verifier = TemporalPPEVerifier(
            TEMPORAL_CONFIG
        )

        local_manager = IncidentManager(
            config=INCIDENT_CONFIG,

            source_video=video_path.name,

            session_id=session_id
        )

        # ----------------------------------------
        # 4. Initialize video output
        # ----------------------------------------

        output_path = run_dir / "annotated.mp4"

        writer = None

        if save_video:

            writer = cv2.VideoWriter(
                str(output_path),

                cv2.VideoWriter_fourcc(*"mp4v"),

                target_fps,

                (width, height)
            )

            if not writer.isOpened():

                cap.release()
                writer.release()

                raise RuntimeError(
                    "Could not initialize video writer."
                )

        # ----------------------------------------
        # 5. Initialize counters
        # ----------------------------------------

        frame_records = []

        latency_rows = []

        raw_states = Counter()

        temporal_states = Counter()

        class_counter = Counter()

        track_ids = set()

        ppe_accounting = Counter()

        source_index = 0

        processed_index = 0

        worker_observations = 0

        next_sample_time = 0.0

        sample_interval = 1.0 / target_fps

        evidence_index = []

        last_processed_timestamp = None

        start_time = time.perf_counter()

        # ----------------------------------------
        # 6. Process complete video
        # ----------------------------------------

        try:

            while True:

                success, frame = cap.read()

                if not success:
                    break

                timestamp = source_index / fps

                if timestamp + 1e-9 < next_sample_time:

                    source_index += 1
                    continue

                frame_start = time.perf_counter()

                # A. YOLO detection

                detections, detection_ms = detect_frame(
                    frame
                )

                for detection in detections:

                    class_counter[
                        detection["class"]
                    ] += 1

                # B. Worker tracking

                stage_start = time.perf_counter()

                workers = update_worker_tracks(
                    local_tracker,

                    detections,

                    frame.shape[:2]
                )

                tracking_ms = (
                    time.perf_counter() - stage_start
                ) * 1000

                # C. PPE association

                stage_start = time.perf_counter()

                association = process_worker_association(
                    workers,
                    detections
                )

                association_ms = (
                    time.perf_counter() - stage_start
                ) * 1000

                ppe_accounting["raw"] += (
                    association["raw_ppe_count"]
                )

                ppe_accounting["assigned"] += (
                    association["assigned_ppe_count"]
                )

                ppe_accounting["unassigned"] += (
                    association["unassigned_ppe_count"]
                )

                ppe_accounting["duplicates"] += (
                    association["duplicate_ppe_count"]
                )

                # D. Temporal verification

                stage_start = time.perf_counter()

                verified_workers = []

                for worker in association["workers"]:

                    result = local_verifier.update(
                        worker,
                        timestamp
                    )

                    verified_workers.append(result)

                    track_ids.add(
                        worker["track_id"]
                    )

                    raw_states[
                        worker["overall_state"]
                    ] += 1

                    temporal_states[
                        result["temporal_overall_state"]
                    ] += 1

                temporal_ms = (
                    time.perf_counter() - stage_start
                ) * 1000

                worker_observations += len(
                    verified_workers
                )

                # E. Incident management

                stage_start = time.perf_counter()

                previous_event_count = len(
                    local_manager.events
                )

                local_manager.process_frame(
                    verified_workers,

                    timestamp,

                    source_index
                )

                new_events = local_manager.events[
                    previous_event_count:
                ]

                incident_ms = (
                    time.perf_counter() - stage_start
                ) * 1000

                # F. Visualization and evidence

                stage_start = time.perf_counter()

                annotated = draw_temporal_workers(
                    frame,

                    verified_workers,

                    timestamp,

                    len(
                        local_manager.active_incidents
                    )
                )

                if writer is not None:

                    writer.write(annotated)

                for event in new_events:

                    if (
                        event["event_type"]
                        == "INCIDENT_OPENED"
                    ):

                        incident_id = event[
                            "incident"
                        ]["incident_id"]

                        raw_evidence_path = (
                            evidence_dir
                            / f"{incident_id}_original.jpg"
                        )

                        annotated_evidence_path = (
                            evidence_dir
                            / f"{incident_id}_annotated.jpg"
                        )

                        assert cv2.imwrite(
                            str(raw_evidence_path),
                            frame
                        )

                        assert cv2.imwrite(
                            str(annotated_evidence_path),
                            annotated
                        )

                        evidence_index.append({
                            "incident_id": incident_id,

                            "event_id": event["event_id"],

                            "source_frame": source_index,

                            "timestamp_seconds": timestamp,

                            "original_image": str(
                                raw_evidence_path.relative_to(
                                    run_dir
                                )
                            ),

                            "annotated_image": str(
                                annotated_evidence_path.relative_to(
                                    run_dir
                                )
                            )
                        })

                visualization_ms = (
                    time.perf_counter() - stage_start
                ) * 1000

                # G. Persist frame-level results

                frame_records.append({
                    "source_frame": source_index,

                    "processed_frame": processed_index,

                    "timestamp_seconds": timestamp,

                    "workers": verified_workers,

                    "raw_detection_count": len(detections),

                    "raw_detections": detections,

                    "unassigned_ppe":
                        association["unassigned_ppe"],

                    "duplicate_ppe":
                        association["duplicate_ppe"],

                    "active_incidents": len(
                        local_manager.active_incidents
                    )
                })

                total_frame_ms = (
                    time.perf_counter() - frame_start
                ) * 1000

                latency_rows.append({
                    "processed_frame": processed_index,

                    "detection_ms": detection_ms,

                    "tracking_ms": tracking_ms,

                    "association_ms": association_ms,

                    "temporal_ms": temporal_ms,

                    "incident_ms": incident_ms,

                    "visualization_ms": visualization_ms,

                    "total_frame_ms": total_frame_ms
                })

                last_processed_timestamp = timestamp

                processed_index += 1

                source_index += 1

                next_sample_time += sample_interval

                if processed_index % 25 == 0:

                    print(
                        f"{video_path.name} | "
                        f"Frames: {processed_index} | "
                        f"Time: {timestamp:.2f}s | "
                        f"Workers: {len(workers)}"
                    )

        finally:

            cap.release()

            if writer is not None:

                writer.release()

        processing_seconds = (
            time.perf_counter() - start_time
        )

        assert processed_index > 0

        assert last_processed_timestamp is not None

        complete_source = (
            frame_count <= 0
            or source_index >= frame_count
        )

        # ----------------------------------------
        # 7. Finalize incidents
        # ----------------------------------------

        final_timestamp = (
            source_index / fps
        )

        local_manager.finalize(final_timestamp)

        incidents = local_manager.closed_incidents

        events = local_manager.events

        assert not local_manager.active_incidents

        assert all(
            not incident["confirmed_violation"]

            for incident in incidents
        )

        assert sum(raw_states.values()) == (
            worker_observations
        )

        assert sum(temporal_states.values()) == (
            worker_observations
        )

        assert ppe_accounting["raw"] == (
            ppe_accounting["assigned"]

            + ppe_accounting["unassigned"]

            + ppe_accounting["duplicates"]
        )

        # ----------------------------------------
        # 8. Generate benchmark
        # ----------------------------------------

        latency_df = pd.DataFrame(latency_rows)

        latency_columns = [
            column
            for column in latency_df.columns
            if column.endswith("_ms")
        ]

        latency_summary = {

            column: {
                "mean": float(
                    latency_df[column].mean()
                ),

                "median": float(
                    latency_df[column].median()
                ),

                "p95": float(
                    latency_df[column].quantile(0.95)
                )
            }

            for column in latency_columns
        }

        observed_duration = source_index / fps

        summary = {
            "schema_version": "1.0.0",

            "session_id": session_id,

            "configuration_id": configuration_id,

            "source_video": video_path.name,

            "source_video_sha256": source_hash,

            "model_id": "EXP04",

            "model_version": "1.0.0",

            "checkpoint_sha256": model_hash,

            "configuration_sha256": config_hash,

            "source_duration_seconds": duration,

            "source_frames": frame_count,

            "source_frames_read": source_index,

            "source_complete": complete_source,

            "source_fps": fps,

            "processing_fps": target_fps,

            "processed_frames": processed_index,

            "worker_observations": worker_observations,

            "distinct_track_ids": len(track_ids),

            "raw_state_distribution": dict(raw_states),

            "temporal_state_distribution":
                dict(temporal_states),

            "class_detections": dict(class_counter),

            "ppe_accounting": dict(ppe_accounting),

            "suspected_incidents": len(incidents),

            "lifecycle_events": len(events),

            "confirmed_violations": 0,

            "processing_seconds": processing_seconds,

            "end_to_end_fps":
                processed_index / processing_seconds,

            "real_time_factor":
                observed_duration / processing_seconds,

            "latency": latency_summary,

            "human_review_required": True,

            "automatic_alerts": False,

            "production_approved": False,

            "device": str(DEVICE)
        }

        # ----------------------------------------
        # 9. Save persistent outputs
        # ----------------------------------------

        outputs = {
            "summary.json": summary,

            "session_config.json": session_config,

            "frame_records.json": frame_records,

            "incidents.json": incidents,

            "evidence_index.json": evidence_index
        }

        for filename, payload in outputs.items():

            with open(run_dir / filename, "w") as f:

                json.dump(
                    payload,
                    f,
                    indent=2,
                    allow_nan=False
                )

        with open(run_dir / "events.jsonl", "w") as f:

            for event in events:

                f.write(
                    json.dumps(
                        event,
                        allow_nan=False
                    ) + "\n"
                )

        latency_df.to_csv(
            run_dir / "latency.csv",
            index=False
        )

        print("\nUNIFIED PIPELINE COMPLETED")

        print("Video:", video_path.name)

        print("Processed frames:", processed_index)

        print("Worker observations:", worker_observations)

        print("Track IDs:", sorted(track_ids))

        print("Suspected incidents:", len(incidents))

        print(
            "End-to-end FPS:",
            round(summary["end_to_end_fps"], 3)
        )

        print(
            "Real-time factor:",
            round(summary["real_time_factor"], 3)
        )

        print("Complete source:", complete_source)

        print("Output directory:", run_dir)

        if not complete_source:

            print(
                "WARNING: Video decoding ended "
                "before the reported source frame count."
            )

        return {
            "summary": summary,

            "run_dir": run_dir,

            "video_path": (
                output_path if save_video else None
            ),

            "latency_df": latency_df,

            "incidents": incidents,

            "events": events
        }


    return run_unified_pipeline
