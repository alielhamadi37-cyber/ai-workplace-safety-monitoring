from copy import deepcopy

import pytest


def test_empty_session_creates_no_incidents(
    incident_manager
):

    incident_manager.process_frame(
        [],
        0.0,
        0
    )

    incident_manager.finalize(1.0)

    assert len(incident_manager.closed_incidents) == 0

    assert len(incident_manager.events) == 0


def test_temporal_incident_lifecycle(
    incident_manager,
    verifier,
    associator,
    worker,
    helmet_detection,
    no_helmet_detection,
    vest_detection
):

    for index in range(50):

        timestamp = index / 5.0

        if 10 <= index < 30:

            detections = [
                no_helmet_detection,
                vest_detection
            ]

        else:

            detections = [
                helmet_detection,
                vest_detection
            ]

        association = associator.process_worker_association(
            [deepcopy(worker)],
            deepcopy(detections)
        )

        observation = association["workers"][0]

        verified_worker = verifier.update(
            observation,
            timestamp
        )

        incident_manager.process_frame(
            [verified_worker],
            timestamp,
            index
        )

    incident_manager.finalize(10.0)

    incidents = incident_manager.closed_incidents

    events = incident_manager.events

    assert len(incidents) == 1

    assert len(events) == 2

    incident = incidents[0]

    assert incident["opened_at_seconds"] == pytest.approx(3.4)

    assert incident["closed_at_seconds"] == pytest.approx(8.2)

    assert incident["duration_seconds"] == pytest.approx(4.8)

    assert incident["confirmed_violation"] is False

    assert incident["human_review_required"] is True

    assert incident["review_status"] == "PENDING_REVIEW"

    assert [
        event["event_type"]
        for event in events
    ] == [
        "INCIDENT_OPENED",
        "INCIDENT_CLOSED"
    ]

    assert len({
        event["event_id"]
        for event in events
    }) == 2

    assert len({
        event["incident"]["incident_id"]
        for event in events
    }) == 1


def test_track_loss_does_not_confirm_violation(
    incident_manager,
    verifier,
    associator,
    worker,
    no_helmet_detection,
    vest_detection
):

    for index in range(15):

        association = associator.process_worker_association(
            [deepcopy(worker)],
            deepcopy([
                no_helmet_detection,
                vest_detection
            ])
        )

        verified_worker = verifier.update(
            association["workers"][0],
            index / 5.0
        )

        incident_manager.process_frame(
            [verified_worker],
            index / 5.0,
            index
        )

    incident_manager.process_frame(
        [],
        4.0,
        20
    )

    incident_manager.finalize(5.0)

    assert len(incident_manager.closed_incidents) == 1

    incident = incident_manager.closed_incidents[0]

    assert incident[
        "closure_reason"
    ] == "TRACK_LOST_UNVERIFIED"

    assert incident["confirmed_violation"] is False
