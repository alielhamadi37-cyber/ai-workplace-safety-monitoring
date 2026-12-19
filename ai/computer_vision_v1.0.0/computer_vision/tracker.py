"""Standalone tracker module."""

import numpy as np
import torch

from ultralytics.engine.results import Boxes


def create_person_boxes(
    detections,
    frame_shape
):

    rows = [
        [
            *detection["bbox"],
            detection["confidence"],
            detection["class_id"]
        ]

        for detection in detections

        if detection["class_id"] == 3
    ]

    array = np.asarray(
        rows,
        dtype=np.float32
    ).reshape(-1, 6)

    return Boxes(
        torch.from_numpy(array),
        orig_shape=frame_shape
    ).numpy()


def update_worker_tracks(
    tracker,
    detections,
    frame_shape
):

    person_boxes = create_person_boxes(
        detections,
        frame_shape
    )

    tracks = np.asarray(
        tracker.update(person_boxes)
    )

    workers = []

    if tracks.size == 0:

        return workers

    assert tracks.ndim == 2
    assert tracks.shape[1] == 8

    for track in tracks:

        class_id = int(track[6])

        assert class_id == 3

        workers.append({
            "track_id": int(track[4]),

            "class_id": class_id,

            "class": "person",

            "confidence": float(track[5]),

            "bbox": [
                float(value)
                for value in track[:4]
            ],

            "detection_index": int(track[7])
        })

    assert len({
        worker["track_id"]
        for worker in workers
    }) == len(workers)

    return workers
