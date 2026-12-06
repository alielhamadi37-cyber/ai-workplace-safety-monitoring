import pytest


def test_bbox_area(associator):

    assert associator.bbox_area(
        [0, 0, 10, 20]
    ) == 200


def test_zero_area(associator):

    assert associator.bbox_area(
        [10, 10, 10, 20]
    ) == 0


def test_identical_bbox_iou(associator):

    assert associator.bbox_iou(
        [0, 0, 20, 20],
        [0, 0, 20, 20]
    ) == pytest.approx(1.0)


def test_disjoint_bbox_iou(associator):

    assert associator.bbox_iou(
        [0, 0, 10, 10],
        [20, 20, 30, 30]
    ) == pytest.approx(0.0)


def test_partial_bbox_iou(associator):

    assert associator.bbox_iou(
        [0, 0, 10, 10],
        [5, 0, 15, 10]
    ) == pytest.approx(1 / 3)


def test_bbox_center(associator):

    center = associator.bbox_center(
        [0, 0, 20, 40]
    )

    assert tuple(center) == (10, 20)


def test_compliant_worker(
    associator,
    worker,
    helmet_detection,
    vest_detection
):

    result = associator.process_worker_association(
        [worker],
        [helmet_detection, vest_detection]
    )

    assert len(result["workers"]) == 1

    assert result["workers"][0][
        "overall_state"
    ] == "COMPLIANT"


def test_missing_helmet_candidate(
    associator,
    worker,
    no_helmet_detection,
    vest_detection
):

    result = associator.process_worker_association(
        [worker],
        [no_helmet_detection, vest_detection]
    )

    assert result["workers"][0][
        "overall_state"
    ] == "SUSPECTED_VIOLATION"


def test_missing_evidence_remains_unknown(
    associator,
    worker
):

    result = associator.process_worker_association(
        [worker],
        []
    )

    assert result["workers"][0][
        "overall_state"
    ] == "UNKNOWN"


def test_conflicting_helmet_evidence(
    associator,
    worker,
    helmet_detection,
    no_helmet_detection,
    vest_detection
):

    result = associator.process_worker_association(
        [worker],
        [
            helmet_detection,
            no_helmet_detection,
            vest_detection
        ]
    )

    assert result["workers"][0][
        "overall_state"
    ] == "UNKNOWN"


def test_duplicate_ppe_accounting(
    associator,
    worker,
    helmet_detection
):

    duplicate = {
        **helmet_detection,
        "confidence": 0.75
    }

    result = associator.process_worker_association(
        [worker],
        [helmet_detection, duplicate]
    )

    assert result["raw_ppe_count"] == 2

    assert result["assigned_ppe_count"] == 1

    assert result["duplicate_ppe_count"] == 1


def test_no_worker_no_assignment(
    associator,
    helmet_detection
):

    result = associator.process_worker_association(
        [],
        [helmet_detection]
    )

    assert len(result["workers"]) == 0

    assert result["assigned_ppe_count"] == 0

    assert result["unassigned_ppe_count"] == 1
