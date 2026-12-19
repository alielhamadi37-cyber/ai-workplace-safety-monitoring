from copy import deepcopy


def build_observation(
    associator,
    worker,
    detections
):

    result = associator.process_worker_association(
        [deepcopy(worker)],
        deepcopy(detections)
    )

    return result["workers"][0]


def test_single_negative_observation_not_confirmed(
    verifier,
    associator,
    worker,
    no_helmet_detection,
    vest_detection
):

    observation = build_observation(
        associator,
        worker,
        [no_helmet_detection, vest_detection]
    )

    result = verifier.update(
        observation,
        0.0
    )

    assert result[
        "temporal_overall_state"
    ] == "UNKNOWN"


def test_persistent_compliance(
    verifier,
    associator,
    worker,
    helmet_detection,
    vest_detection
):

    for index in range(15):

        observation = build_observation(
            associator,
            worker,
            [helmet_detection, vest_detection]
        )

        result = verifier.update(
            observation,
            index / 5.0
        )

    assert result[
        "temporal_overall_state"
    ] == "COMPLIANT"


def test_persistent_negative_evidence(
    verifier,
    associator,
    worker,
    no_helmet_detection,
    vest_detection
):

    for index in range(15):

        observation = build_observation(
            associator,
            worker,
            [no_helmet_detection, vest_detection]
        )

        result = verifier.update(
            observation,
            index / 5.0
        )

    assert result[
        "temporal_overall_state"
    ] == "SUSPECTED_VIOLATION"


def test_missing_evidence_remains_unknown(
    verifier,
    associator,
    worker
):

    for index in range(15):

        observation = build_observation(
            associator,
            worker,
            []
        )

        result = verifier.update(
            observation,
            index / 5.0
        )

    assert result[
        "temporal_overall_state"
    ] == "UNKNOWN"


def test_tracking_gap_resets_evidence(
    verifier,
    associator,
    worker,
    no_helmet_detection,
    vest_detection
):

    for index in range(10):

        observation = build_observation(
            associator,
            worker,
            [no_helmet_detection, vest_detection]
        )

        result = verifier.update(
            observation,
            index / 5.0
        )

    assert result[
        "temporal_overall_state"
    ] == "SUSPECTED_VIOLATION"

    observation = build_observation(
        associator,
        worker,
        [no_helmet_detection, vest_detection]
    )

    result = verifier.update(
        observation,
        4.0
    )

    assert result[
        "temporal_overall_state"
    ] == "UNKNOWN"


def test_track_histories_are_independent(
    verifier,
    associator,
    worker,
    no_helmet_detection,
    vest_detection
):

    for index in range(15):

        observation = build_observation(
            associator,
            worker,
            [no_helmet_detection, vest_detection]
        )

        verifier.update(
            observation,
            index / 5.0
        )

    second_worker = {
        **worker,
        "track_id": 2
    }

    observation = build_observation(
        associator,
        second_worker,
        [no_helmet_detection, vest_detection]
    )

    result = verifier.update(
        observation,
        3.0
    )

    assert result[
        "temporal_overall_state"
    ] == "UNKNOWN"
