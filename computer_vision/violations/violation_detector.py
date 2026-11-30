"""Legacy prototype violation detector.

Deprecated in favor of the validated ``computer_vision_v1.0.0`` (EXP04)
temporal verification pipeline. Retained temporarily for compatibility;
missing positive detections are treated as ``UNKNOWN`` rather than
violations.
"""


class ViolationDetector:
    """Legacy equipment-state classifier (does not infer absence from omission)."""

    def __init__(self, confidence_threshold=0.5):
        self.confidence_threshold = confidence_threshold

    def classify_worker_state(self, worker_detections, equipment_detections):
        """Return per-worker compliance and equipment states without assuming omission = violation."""
        results = []

        for worker in worker_detections:
            track_id = worker.get("track_id")
            if track_id is None:
                continue

            worker_equipment = [
                item for item in equipment_detections
                if item.get("worker_track_id") == track_id
                and item.get("confidence", 0) >= self.confidence_threshold
            ]
            classes = {item.get("class_name") for item in worker_equipment}

            helmet_state = self._resolve_equipment_state(classes, "helmet", "no-helmet")
            vest_state = self._resolve_equipment_state(classes, "vest", "no-vest")

            if helmet_state == "SUSPECTED_ABSENT" or vest_state == "SUSPECTED_ABSENT":
                worker_state = "SUSPECTED_VIOLATION"
            elif helmet_state == "PRESENT" and vest_state == "PRESENT":
                worker_state = "COMPLIANT"
            else:
                worker_state = "UNKNOWN"

            results.append({
                "track_id": track_id,
                "worker_state": worker_state,
                "helmet_state": helmet_state,
                "vest_state": vest_state,
            })

        return results

    def detect_violations(self, worker_detections, equipment_detections):
        """Return suspected violations only when explicit negative classes are detected."""
        violations = []
        for entry in self.classify_worker_state(worker_detections, equipment_detections):
            if entry["helmet_state"] == "SUSPECTED_ABSENT":
                violations.append({
                    "track_id": entry["track_id"],
                    "violation_type": "NO_HELMET",
                    "worker_state": entry["worker_state"],
                    "equipment_state": "SUSPECTED_ABSENT",
                })
            if entry["vest_state"] == "SUSPECTED_ABSENT":
                violations.append({
                    "track_id": entry["track_id"],
                    "violation_type": "NO_VEST",
                    "worker_state": entry["worker_state"],
                    "equipment_state": "SUSPECTED_ABSENT",
                })
        return violations

    @staticmethod
    def _resolve_equipment_state(classes, positive_label, negative_label):
        if negative_label in classes:
            return "SUSPECTED_ABSENT"
        if positive_label in classes:
            return "PRESENT"
        return "UNKNOWN"
