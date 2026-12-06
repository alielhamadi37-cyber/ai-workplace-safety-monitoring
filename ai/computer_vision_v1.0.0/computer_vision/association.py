"""Worker-PPE spatial association."""

import numpy as np

from copy import deepcopy
from types import SimpleNamespace


def build_associator(configuration):

    ASSOCIATION_CONFIG = deepcopy(
        configuration
    )

    def bbox_area(box):

        x1, y1, x2, y2 = box

        return (
            max(0.0, x2 - x1)
            * max(0.0, y2 - y1)
        )


    def intersection_area(a, b):

        return (
            max(
                0.0,
                min(a[2], b[2]) - max(a[0], b[0])
            )
            *
            max(
                0.0,
                min(a[3], b[3]) - max(a[1], b[1])
            )
        )


    def bbox_iou(a, b):

        intersection = intersection_area(a, b)

        union = (
            bbox_area(a)
            + bbox_area(b)
            - intersection
        )

        return intersection / max(union, 1e-9)


    def containment_ratio(inner_box, outer_box):

        return (
            intersection_area(inner_box, outer_box)
            / max(bbox_area(inner_box), 1e-9)
        )


    def bbox_center(box):

        return (
            (box[0] + box[2]) / 2,
            (box[1] + box[3]) / 2
        )


    def worker_regions(worker_box):

        x1, y1, x2, y2 = worker_box

        height = y2 - y1

        head = ASSOCIATION_CONFIG["head_region"]

        torso = ASSOCIATION_CONFIG["torso_region"]

        return {
            "head": [
                x1,
                y1 + head["top"] * height,
                x2,
                y1 + head["bottom"] * height
            ],

            "torso": [
                x1,
                y1 + torso["top"] * height,
                x2,
                y1 + torso["bottom"] * height
            ]
        }


    def deduplicate_ppe(detections):

        sorted_detections = sorted(
            detections,

            key=lambda d: d["confidence"],

            reverse=True
        )

        retained = []

        removed = []

        for detection in sorted_detections:

            duplicate = any(
                detection["class_id"]
                == previous["class_id"]

                and

                bbox_iou(
                    detection["bbox"],
                    previous["bbox"]
                )
                >= ASSOCIATION_CONFIG["duplicate_iou"]

                for previous in retained
            )

            if duplicate:

                removed.append(detection)

            else:

                retained.append(detection)

        return retained, removed


    def calculate_association_score(
        worker,
        detection
    ):

        worker_box = worker["bbox"]

        ppe_box = detection["bbox"]

        worker_width = (
            worker_box[2] - worker_box[0]
        )

        worker_height = (
            worker_box[3] - worker_box[1]
        )

        if (
            worker_width
            < ASSOCIATION_CONFIG["minimum_person_width"]

            or

            worker_height
            < ASSOCIATION_CONFIG["minimum_person_height"]
        ):

            return 0.0

        containment = containment_ratio(
            ppe_box,
            worker_box
        )

        if containment < ASSOCIATION_CONFIG[
            "minimum_containment"
        ]:

            return 0.0

        regions = worker_regions(worker_box)

        class_name = detection["class"]

        if class_name in ["helmet", "no-helmet"]:

            region = regions["head"]

        elif class_name in ["vest", "no-vest"]:

            region = regions["torso"]

        else:

            return 0.0

        region_containment = containment_ratio(
            ppe_box,
            region
        )

        if region_containment < 0.20:

            return 0.0

        ppe_x, ppe_y = bbox_center(ppe_box)

        region_x, region_y = bbox_center(region)

        normalized_dx = (
            (ppe_x - region_x)
            / max(worker_width, 1)
        )

        normalized_dy = (
            (ppe_y - region_y)
            / max(worker_height, 1)
        )

        distance = np.sqrt(
            normalized_dx**2
            + normalized_dy**2
        )

        position_score = max(
            0.0,
            1.0 - distance
        )

        association_score = (
            0.40 * containment
            + 0.40 * region_containment
            + 0.20 * position_score
        )

        return float(association_score)


    def associate_ppe_with_workers(
        workers,
        ppe_detections
    ):

        retained, duplicates = deduplicate_ppe(
            ppe_detections
        )

        assignments = {
            worker["track_id"]: []
            for worker in workers
        }

        unassigned = []

        for detection in retained:

            candidates = []

            for worker in workers:

                score = calculate_association_score(
                    worker,
                    detection
                )

                if score >= ASSOCIATION_CONFIG[
                    "minimum_association_score"
                ]:

                    candidates.append({
                        "track_id":
                            worker["track_id"],

                        "score": score
                    })

            candidates.sort(
                key=lambda item: item["score"],

                reverse=True
            )

            if not candidates:

                unassigned.append({
                    **detection,
                    "reason": "no_compatible_worker"
                })

                continue

            if len(candidates) >= 2:

                margin = (
                    candidates[0]["score"]
                    - candidates[1]["score"]
                )

                if margin < ASSOCIATION_CONFIG[
                    "ambiguity_margin"
                ]:

                    unassigned.append({
                        **detection,
                        "reason": "ambiguous_assignment"
                    })

                    continue

            best = candidates[0]

            assignments[
                best["track_id"]
            ].append({
                **detection,

                "association_score":
                    best["score"]
            })

        return assignments, unassigned, duplicates


    def resolve_equipment_state(
        assigned_detections,
        positive_class,
        negative_class
    ):

        positive = [
            detection
            for detection in assigned_detections
            if detection["class"] == positive_class
        ]

        negative = [
            detection
            for detection in assigned_detections
            if detection["class"] == negative_class
        ]

        best_positive = max(
            positive,

            key=lambda d: d["confidence"],

            default=None
        )

        best_negative = max(
            negative,

            key=lambda d: d["confidence"],

            default=None
        )

        if best_positive and best_negative:

            state = "UNKNOWN"

            reason = "conflicting_evidence"

        elif best_positive:

            state = "PRESENT"

            reason = "positive_evidence"

        elif best_negative:

            state = "SUSPECTED_ABSENT"

            reason = "negative_evidence"

        else:

            state = "UNKNOWN"

            reason = "insufficient_evidence"

        return {
            "state": state,

            "reason": reason,

            "positive_confidence": (
                best_positive["confidence"]
                if best_positive else None
            ),

            "negative_confidence": (
                best_negative["confidence"]
                if best_negative else None
            ),

            "positive_evidence": best_positive,

            "negative_evidence": best_negative
        }


    def determine_worker_ppe(
        worker,
        assigned_detections
    ):

        helmet_status = resolve_equipment_state(
            assigned_detections,

            "helmet",

            "no-helmet"
        )

        vest_status = resolve_equipment_state(
            assigned_detections,

            "vest",

            "no-vest"
        )

        states = [
            helmet_status["state"],

            vest_status["state"]
        ]

        if "SUSPECTED_ABSENT" in states:

            overall = "SUSPECTED_VIOLATION"

        elif all(
            state == "PRESENT"
            for state in states
        ):

            overall = "COMPLIANT"

        else:

            overall = "UNKNOWN"

        return {
            **worker,

            "helmet_status": helmet_status,

            "vest_status": vest_status,

            "overall_state": overall,

            "assigned_ppe": assigned_detections
        }


    def process_worker_association(
        workers,
        detections
    ):

        ppe_detections = [

            detection

            for detection in detections

            if detection["class_id"] != 3
        ]

        assignments, unassigned, duplicates = (
            associate_ppe_with_workers(
                workers,
                ppe_detections
            )
        )

        worker_states = [

            determine_worker_ppe(
                worker,
                assignments[worker["track_id"]]
            )

            for worker in workers
        ]

        assigned_count = sum(
            len(items)
            for items in assignments.values()
        )

        assert len(ppe_detections) == (
            assigned_count
            + len(unassigned)
            + len(duplicates)
        )

        return {
            "workers": worker_states,

            "raw_ppe_count": len(ppe_detections),

            "assigned_ppe_count": assigned_count,

            "unassigned_ppe_count": len(unassigned),

            "duplicate_ppe_count": len(duplicates),

            "unassigned_ppe": unassigned,

            "duplicate_ppe": duplicates
        }


    return SimpleNamespace(
        bbox_area=bbox_area,
        intersection_area=intersection_area,
        bbox_iou=bbox_iou,
        containment_ratio=containment_ratio,
        bbox_center=bbox_center,
        worker_regions=worker_regions,
        deduplicate_ppe=deduplicate_ppe,
        calculate_association_score=calculate_association_score,
        associate_ppe_with_workers=associate_ppe_with_workers,
        resolve_equipment_state=resolve_equipment_state,
        determine_worker_ppe=determine_worker_ppe,
        process_worker_association=process_worker_association
    )
