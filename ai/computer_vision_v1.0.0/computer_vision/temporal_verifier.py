"""Standalone temporal_verifier module."""

from collections import Counter, deque


class TemporalPPEVerifier:

    def __init__(self, config):

        self.config = config

        self.histories = {}

        self.last_seen = {}


    def reset_track(self, track_id):

        for equipment in ["helmet", "vest"]:

            self.histories.pop(
                (track_id, equipment),
                None
            )

        self.last_seen.pop(
            track_id,
            None
        )


    def evaluate_history(self, history):

        counts = Counter(
            item["state"]
            for item in history
        )

        total = len(history)

        positive = counts["PRESENT"]

        negative = counts["SUSPECTED_ABSENT"]

        unknown = counts["UNKNOWN"]

        evidence_span = (
            history[-1]["timestamp"]
            - history[0]["timestamp"]
            if total >= 2 else 0.0
        )

        positive_ratio = positive / max(total, 1)

        negative_ratio = negative / max(total, 1)

        unknown_ratio = unknown / max(total, 1)

        state = "UNKNOWN"

        reason = "insufficient_observations"

        if (
            total >= self.config["minimum_observations"]

            and

            evidence_span + 1e-6 >= self.config[
                "minimum_evidence_span_seconds"
            ]
        ):

            latest = history[-1]

            if latest["reason"] == "conflicting_evidence":

                reason = "current_conflicting_evidence"

            elif unknown_ratio > self.config[
                "maximum_unknown_ratio"
            ] + 1e-9:

                reason = "excessive_uncertainty"

            elif (
                latest["state"] == "SUSPECTED_ABSENT"

                and

                negative >= self.config[
                    "minimum_negative_observations"
                ]

                and

                negative_ratio >= self.config[
                    "negative_ratio_threshold"
                ] - 1e-9
            ):

                state = "SUSPECTED_ABSENT"

                reason = "persistent_negative_evidence"

            elif (
                latest["state"] != "SUSPECTED_ABSENT"

                and

                positive_ratio >= self.config[
                    "positive_ratio_threshold"
                ] - 1e-9
            ):

                state = "PRESENT"

                reason = "stable_positive_evidence"

            else:

                reason = "mixed_temporal_evidence"

        return {
            "state": state,

            "reason": reason,

            "observations": total,

            "positive_count": positive,

            "negative_count": negative,

            "unknown_count": unknown,

            "positive_ratio": positive_ratio,

            "negative_ratio": negative_ratio,

            "unknown_ratio": unknown_ratio,

            "evidence_span_seconds": evidence_span
        }


    def update(self, worker, timestamp):

        track_id = int(worker["track_id"])

        timestamp = float(timestamp)

        previous = self.last_seen.get(track_id)

        if previous is not None:

            assert timestamp > previous

            gap = timestamp - previous

            if gap > self.config[
                "maximum_observation_gap_seconds"
            ]:

                self.reset_track(track_id)

        self.last_seen[track_id] = timestamp

        temporal_states = {}

        for equipment in ["helmet", "vest"]:

            key = (track_id, equipment)

            history = self.histories.setdefault(
                key,
                deque()
            )

            raw_status = worker[
                f"{equipment}_status"
            ]

            history.append({
                "timestamp": timestamp,

                "state": raw_status["state"],

                "reason": raw_status["reason"]
            })

            while (
                history

                and

                timestamp - history[0]["timestamp"]
                > self.config["window_seconds"]
            ):

                history.popleft()

            temporal_states[equipment] = (
                self.evaluate_history(history)
            )

        states = [
            temporal_states["helmet"]["state"],

            temporal_states["vest"]["state"]
        ]

        if "SUSPECTED_ABSENT" in states:

            overall = "SUSPECTED_VIOLATION"

        elif all(s == "PRESENT" for s in states):

            overall = "COMPLIANT"

        else:

            overall = "UNKNOWN"

        return {
            **worker,

            "temporal_helmet":
                temporal_states["helmet"],

            "temporal_vest":
                temporal_states["vest"],

            "temporal_overall_state":
                overall
        }
