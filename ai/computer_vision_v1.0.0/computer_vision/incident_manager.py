"""Standalone incident_manager module."""

from copy import deepcopy
from uuid import uuid5, NAMESPACE_URL


class IncidentManager:

    def __init__(
        self,
        config,
        source_video,
        session_id
    ):

        self.config = config

        self.source_video = source_video

        self.session_id = session_id

        self.active_incidents = {}

        self.closed_incidents = []

        self.events = []

        self.last_seen = {}

        self.last_timestamp = None


    def emit_event(
        self,
        event_type,
        incident,
        timestamp
    ):

        event = {
            "schema_version":
                self.config["schema_version"],

            "event_id": str(uuid5(
                NAMESPACE_URL,
                (
                    f"{incident['incident_id']}:"
                    f"{event_type}:{timestamp:.6f}"
                )
            )),

            "event_type": event_type,

            "timestamp_seconds": float(timestamp),

            "incident": deepcopy(incident),

            "human_review_required": True,

            "automatic_alerts": False
        }

        self.events.append(event)

        return event


    def open_incident(
        self,
        worker,
        equipment,
        timestamp,
        source_frame
    ):

        track_id = int(worker["track_id"])

        key = (track_id, equipment)

        evidence = worker[
            f"temporal_{equipment}"
        ]

        incident_id = str(uuid5(
            NAMESPACE_URL,
            (
                f"{self.session_id}:"
                f"{track_id}:{equipment}:"
                f"{timestamp:.6f}"
            )
        ))

        incident = {
            "incident_id": incident_id,

            "session_id": self.session_id,

            "source_video": self.source_video,

            "model_id": "EXP04",

            "model_version": "1.0.0",

            "track_id": track_id,

            "equipment": equipment,

            "violation_type": f"no-{equipment}",

            "status": "OPEN",

            "review_status": "PENDING_REVIEW",

            "opened_at_seconds": float(timestamp),

            "last_negative_at_seconds":
                float(timestamp),

            "last_observed_at_seconds":
                float(timestamp),

            "closed_at_seconds": None,

            "closure_reason": None,

            "duration_seconds": None,

            "negative_observations": 1,

            "recovery_streak": 0,

            "peak_negative_ratio": float(
                evidence["negative_ratio"]
            ),

            "opening_source_frame":
                int(source_frame),

            "latest_source_frame":
                int(source_frame),

            "worker_bbox": worker.get("bbox"),

            "human_review_required": True,

            "confirmed_violation": False
        }

        self.active_incidents[key] = incident

        self.emit_event(
            "INCIDENT_OPENED",
            incident,
            timestamp
        )


    def close_incident(
        self,
        key,
        timestamp,
        reason
    ):

        incident = self.active_incidents.pop(key)

        incident["status"] = "CLOSED"

        incident["closed_at_seconds"] = float(
            timestamp
        )

        incident["closure_reason"] = reason

        incident["duration_seconds"] = float(
            timestamp
            - incident["opened_at_seconds"]
        )

        self.closed_incidents.append(
            deepcopy(incident)
        )

        self.emit_event(
            "INCIDENT_CLOSED",
            incident,
            timestamp
        )


    def expire_missing_tracks(
        self,
        timestamp
    ):

        expired_tracks = [

            track_id

            for track_id, last_seen
            in self.last_seen.items()

            if timestamp - last_seen >
            self.config[
                "maximum_tracking_gap_seconds"
            ] + 1e-9
        ]

        for track_id in expired_tracks:

            for equipment in ["helmet", "vest"]:

                key = (track_id, equipment)

                if key in self.active_incidents:

                    self.close_incident(
                        key,
                        timestamp,
                        "TRACK_LOST_UNVERIFIED"
                    )

            self.last_seen.pop(track_id, None)


    def process_frame(
        self,
        workers,
        timestamp,
        source_frame
    ):

        timestamp = float(timestamp)

        if self.last_timestamp is not None:

            assert timestamp > self.last_timestamp

        self.last_timestamp = timestamp

        # Expire stale tracks before processing new
        # observations, including reappearing IDs.

        self.expire_missing_tracks(timestamp)

        for worker in workers:

            track_id = int(worker["track_id"])

            self.last_seen[track_id] = timestamp

            for equipment in ["helmet", "vest"]:

                key = (track_id, equipment)

                evidence = worker[
                    f"temporal_{equipment}"
                ]

                state = evidence["state"]

                raw_state = worker[
                    f"{equipment}_status"
                ]["state"]

                if state == "SUSPECTED_ABSENT":

                    if key not in self.active_incidents:

                        self.open_incident(
                            worker,
                            equipment,
                            timestamp,
                            source_frame
                        )

                    else:

                        incident = (
                            self.active_incidents[key]
                        )

                        incident["negative_observations"] += 1

                        incident["last_negative_at_seconds"] = (
                            timestamp
                        )

                        incident["recovery_streak"] = 0

                        incident["peak_negative_ratio"] = max(
                            incident["peak_negative_ratio"],
                            evidence["negative_ratio"]
                        )

                elif key in self.active_incidents:

                    incident = self.active_incidents[key]

                    # Recovery requires current positive
                    # evidence, not historical evidence alone.

                    if (
                        state == "PRESENT"
                        and raw_state == "PRESENT"
                    ):

                        incident["recovery_streak"] += 1

                    else:

                        incident["recovery_streak"] = 0

                if key in self.active_incidents:

                    incident = self.active_incidents[key]

                    incident["last_observed_at_seconds"] = (
                        timestamp
                    )

                    incident["latest_source_frame"] = int(
                        source_frame
                    )

                    incident["worker_bbox"] = worker.get(
                        "bbox"
                    )

                    if incident["recovery_streak"] >= (
                        self.config["recovery_observations"]
                    ):

                        self.close_incident(
                            key,
                            timestamp,
                            "RECOVERED_POSITIVE_EVIDENCE"
                        )


    def finalize(self, timestamp):

        for key in list(self.active_incidents):

            self.close_incident(
                key,
                timestamp,
                "VIDEO_ENDED_UNVERIFIED"
            )
