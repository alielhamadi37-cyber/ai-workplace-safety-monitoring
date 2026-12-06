"""Frozen YOLO11n PPE detector."""

import time

from copy import deepcopy
from threading import RLock

import torch
from ultralytics import YOLO

from .config import sha256_file


def resolve_device(device="auto"):

    if device == "auto":

        return (
            0
            if torch.cuda.is_available()
            else "cpu"
        )

    if device == "cpu":

        return "cpu"

    if isinstance(device, str):

        if device == "cuda":

            device = 0

        elif device.startswith("cuda:"):

            device = int(device.split(":")[1])

        elif device.isdigit():

            device = int(device)

        else:

            raise ValueError(
                f"Unsupported device: {device}"
            )

    if isinstance(device, int) and not isinstance(device, bool):

        if not torch.cuda.is_available():

            raise RuntimeError(
                "CUDA requested but unavailable."
            )

        if not 0 <= device < torch.cuda.device_count():

            raise ValueError(
                f"Invalid CUDA device index: {device}"
            )

        return device

    raise ValueError(
        f"Unsupported device: {device}"
    )


def build_detector(
    configuration,
    device="auto"
):

    DEVICE = resolve_device(device)

    CLASS_NAMES = deepcopy(
        configuration.class_names
    )

    VIDEO_CONFIG = deepcopy(
        configuration.video_config
    )

    if sha256_file(configuration.model_path) != (
        configuration.model_sha256
    ):

        raise ValueError(
            "Model integrity verification failed."
        )

    model = YOLO(
        str(configuration.model_path)
    )

    actual_names = {
        int(key): value
        for key, value in model.names.items()
    }

    if actual_names != CLASS_NAMES:

        raise ValueError(
            "Loaded model classes do not match configuration."
        )

    prediction_lock = RLock()

    def detect_frame(frame):

        start_time = time.perf_counter()

        result = model.predict(
            source=frame,

            imgsz=VIDEO_CONFIG["imgsz"],

            conf=VIDEO_CONFIG["minimum_confidence"],

            iou=VIDEO_CONFIG["nms_iou"],

            max_det=VIDEO_CONFIG["max_det"],

            agnostic_nms=VIDEO_CONFIG["agnostic_nms"],

            device=DEVICE,

            verbose=False
        )[0]

        inference_elapsed_ms = (
            time.perf_counter() - start_time
        ) * 1000

        detections = []

        if result.boxes is not None:

            boxes = result.boxes.xyxy.cpu().numpy()

            scores = result.boxes.conf.cpu().numpy()

            classes = (
                result.boxes.cls.int().cpu().numpy()
            )

            for box, score, class_id in zip(
                boxes, scores, classes
            ):

                class_id = int(class_id)
                score = float(score)

                threshold = VIDEO_CONFIG[
                    "class_thresholds"
                ][class_id]

                if score < threshold:
                    continue

                detection = {
                    "class_id": class_id,

                    "class": CLASS_NAMES[class_id],

                    "confidence": score,

                    "bbox": [
                        float(value)
                        for value in box
                    ],

                    "evidence_level": "standard"
                }

                if class_id == 1:

                    detection["evidence_level"] = (
                        "high_confidence"
                        if score >= VIDEO_CONFIG[
                            "no_helmet_high_confidence"
                        ]
                        else "candidate"
                    )

                elif class_id == 2:

                    detection["evidence_level"] = (
                        "candidate"
                    )

                detections.append(detection)

        return detections, inference_elapsed_ms


    def predict_frame(*args, **kwargs):

        with prediction_lock:

            return detect_frame(
                *args,
                **kwargs
            )

    return predict_frame, DEVICE
