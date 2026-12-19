
import sys
import json

from pathlib import Path
from collections import Counter

from computer_vision.config import load_configuration
from computer_vision.association import build_associator
from computer_vision.temporal_verifier import TemporalPPEVerifier
from computer_vision.incident_manager import IncidentManager


package_root = Path(sys.argv[1])

tracking_path = Path(sys.argv[2])

config = load_configuration(
    package_root
)

associator = build_associator(
    config.association_config
)

verifier = TemporalPPEVerifier(
    config.temporal_config
)

manager = IncidentManager(
    config=config.incident_config,
    source_video="baseline_regression",
    session_id="standalone_cached_test"
)


with tracking_path.open(
    encoding="utf-8"
) as stream:

    payload = json.load(stream)


assert payload["checkpoint_sha256"] == (
    config.model_sha256
)

assert payload["configuration_sha256"] == (
    config.configuration_sha256
)


raw_states = Counter()

temporal_states = Counter()

accounting = Counter()

observations = 0

track_ids = set()


for record in payload["frames"]:

    workers = record["workers"]

    detections = record["ppe_detections"]

    association = associator.process_worker_association(
        workers,
        detections
    )

    accounting["raw"] += (
        association["raw_ppe_count"]
    )

    accounting["assigned"] += (
        association["assigned_ppe_count"]
    )

    accounting["unassigned"] += (
        association["unassigned_ppe_count"]
    )

    accounting["duplicates"] += (
        association["duplicate_ppe_count"]
    )

    timestamp = record["timestamp_seconds"]

    verified_workers = []

    for worker in association["workers"]:

        raw_states[
            worker["overall_state"]
        ] += 1

        verified_worker = verifier.update(
            worker,
            timestamp
        )

        temporal_states[
            verified_worker["temporal_overall_state"]
        ] += 1

        track_ids.add(
            worker["track_id"]
        )

        observations += 1

        verified_workers.append(
            verified_worker
        )

    manager.process_frame(
        verified_workers,
        timestamp,
        record["source_frame"]
    )


manager.finalize(
    payload["frames"][-1]["timestamp_seconds"]
)


results = {
    "processed_frames":
        len(payload["frames"]),

    "worker_observations":
        observations,

    "track_ids":
        len(track_ids),

    "raw_compliant":
        raw_states["COMPLIANT"],

    "raw_unknown":
        raw_states["UNKNOWN"],

    "raw_suspected":
        raw_states["SUSPECTED_VIOLATION"],

    "temporal_compliant":
        temporal_states["COMPLIANT"],

    "temporal_unknown":
        temporal_states["UNKNOWN"],

    "temporal_suspected":
        temporal_states["SUSPECTED_VIOLATION"],

    "raw_ppe":
        accounting["raw"],

    "assigned_ppe":
        accounting["assigned"],

    "unassigned_ppe":
        accounting["unassigned"],

    "duplicates_removed":
        accounting["duplicates"],

    "suspected_incidents":
        len(manager.closed_incidents),

    "events":
        len(manager.events)
}


expected = {
    "processed_frames": 88,
    "worker_observations": 97,
    "track_ids": 3,
    "raw_compliant": 69,
    "raw_unknown": 28,
    "raw_suspected": 0,
    "temporal_compliant": 46,
    "temporal_unknown": 51,
    "temporal_suspected": 0,
    "raw_ppe": 229,
    "assigned_ppe": 202,
    "unassigned_ppe": 4,
    "duplicates_removed": 23,
    "suspected_incidents": 0,
    "events": 0
}


print("CACHED BASELINE REGRESSION\n")


for key, expected_value in expected.items():

    actual_value = results[key]

    status = (
        "MATCH"
        if actual_value == expected_value
        else "DIFFERENCE"
    )

    print(
        f"{status:12s} | "
        f"{key:25s} | "
        f"Expected: {expected_value:4d} | "
        f"Actual: {actual_value:4d}"
    )


assert results == expected, {

    key: {
        "expected": expected[key],
        "actual": results[key]
    }

    for key in expected

    if results[key] != expected[key]
}


print("PASS: All 15 cached regression checks matched.")
