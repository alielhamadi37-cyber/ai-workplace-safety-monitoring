"""Worker-level and temporal PPE visualization."""

import cv2
import numpy as np

WORKER_STATE_COLORS = {'COMPLIANT': (0, 200, 0), 'SUSPECTED_VIOLATION': (0, 0, 255), 'UNKNOWN': (0, 165, 255)}


def draw_worker_ppe_states(frame, workers):

    output = frame.copy()

    height, width = output.shape[:2]

    for worker in workers:

        x1, y1, x2, y2 = map(
            int,
            worker["bbox"]
        )

        x1 = int(np.clip(x1, 0, width - 1))
        x2 = int(np.clip(x2, 0, width - 1))

        y1 = int(np.clip(y1, 0, height - 1))
        y2 = int(np.clip(y2, 0, height - 1))

        track_id = worker["track_id"]

        overall = worker["overall_state"]

        color = WORKER_STATE_COLORS[overall]

        cv2.rectangle(
            output,
            (x1, y1),
            (x2, y2),
            color,
            3
        )

        lines = [
            f"Worker #{track_id} | {overall}",
            f"Helmet: {worker['helmet_status']['state']}",
            f"Vest: {worker['vest_status']['state']}"
        ]

        text_sizes = [
            cv2.getTextSize(
                line,
                cv2.FONT_HERSHEY_SIMPLEX,
                0.6,
                2
            )[0]
            for line in lines
        ]

        panel_width = max(
            size[0] for size in text_sizes
        ) + 16

        panel_height = 78

        panel_x = max(
            0,
            min(x1, width - panel_width)
        )

        panel_y = (
            y1 - panel_height
            if y1 >= panel_height
            else min(y1, height - panel_height)
        )

        cv2.rectangle(
            output,
            (panel_x, panel_y),
            (
                panel_x + panel_width,
                panel_y + panel_height
            ),
            (25, 25, 25),
            -1
        )

        for i, line in enumerate(lines):

            cv2.putText(
                output,
                line,
                (
                    panel_x + 8,
                    panel_y + 20 + i * 23
                ),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.6,
                color if i == 0 else (255, 255, 255),
                2,
                cv2.LINE_AA
            )

        for status_key in [
            "helmet_status",
            "vest_status"
        ]:

            status = worker[status_key]

            for evidence_key in [
                "positive_evidence",
                "negative_evidence"
            ]:

                detection = status[evidence_key]

                if detection is None:
                    continue

                px1, py1, px2, py2 = map(
                    int,
                    detection["bbox"]
                )

                evidence_color = (
                    (0, 200, 0)
                    if evidence_key == "positive_evidence"
                    else (0, 0, 255)
                )

                cv2.rectangle(
                    output,
                    (px1, py1),
                    (px2, py2),
                    evidence_color,
                    2
                )

    return output


def draw_temporal_workers(
    frame,
    workers,
    timestamp,
    active_incident_count
):

    output = frame.copy()

    height, width = output.shape[:2]

    for worker in workers:

        state = worker["temporal_overall_state"]

        color = WORKER_STATE_COLORS[state]

        x1, y1, x2, y2 = map(
            int,
            worker["bbox"]
        )

        x1 = int(np.clip(x1, 0, width - 1))
        x2 = int(np.clip(x2, 0, width - 1))
        y1 = int(np.clip(y1, 0, height - 1))
        y2 = int(np.clip(y2, 0, height - 1))

        cv2.rectangle(
            output,
            (x1, y1),
            (x2, y2),
            color,
            3
        )

        helmet = worker["temporal_helmet"]["state"]

        vest = worker["temporal_vest"]["state"]

        lines = [
            f"Worker #{worker['track_id']}",

            f"Temporal: {state}",

            f"Helmet: {helmet}",

            f"Vest: {vest}"
        ]

        panel_width = max(
            cv2.getTextSize(
                line,
                cv2.FONT_HERSHEY_SIMPLEX,
                0.55,
                2
            )[0][0]

            for line in lines
        ) + 20

        panel_height = 105

        panel_x = max(
            0,
            min(x1, width - panel_width)
        )

        panel_y = max(
            0,
            min(y1 - panel_height, height - panel_height)
        )

        cv2.rectangle(
            output,
            (panel_x, panel_y),
            (
                panel_x + panel_width,
                panel_y + panel_height
            ),
            (25, 25, 25),
            -1
        )

        for i, line in enumerate(lines):

            cv2.putText(
                output,
                line,
                (
                    panel_x + 10,
                    panel_y + 22 + i * 23
                ),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.55,
                color if i < 2 else (255, 255, 255),
                2,
                cv2.LINE_AA
            )

        for equipment in ["helmet", "vest"]:

            raw_status = worker[
                f"{equipment}_status"
            ]

            for evidence_key in [
                "positive_evidence",
                "negative_evidence"
            ]:

                detection = raw_status[evidence_key]

                if detection is None:
                    continue

                a, b, c, d = map(
                    int,
                    detection["bbox"]
                )

                evidence_color = (
                    (0, 200, 0)

                    if evidence_key == "positive_evidence"

                    else (0, 0, 255)
                )

                cv2.rectangle(
                    output,
                    (a, b),
                    (c, d),
                    evidence_color,
                    2
                )

    cv2.rectangle(
        output,
        (0, 0),
        (min(1000, width), 90),
        (25, 25, 25),
        -1
    )

    cv2.putText(
        output,
        "AI Workplace Safety | Experimental Prototype",
        (15, 32),
        cv2.FONT_HERSHEY_SIMPLEX,
        0.75,
        (255, 255, 255),
        2
    )

    cv2.putText(
        output,

        f"Time: {timestamp:.2f}s | "
        f"Workers: {len(workers)} | "
        f"Open suspected incidents: {active_incident_count}",

        (15, 65),

        cv2.FONT_HERSHEY_SIMPLEX,

        0.65,

        (255, 255, 255),

        2
    )

    return output
