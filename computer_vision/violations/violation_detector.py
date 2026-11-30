class ViolationDetector:
    def __init__(self, confidence_threshold=0.5):
        self.confidence_threshold = confidence_threshold

    def detect_violations(self, worker_detections, equipment_detections):
        violations = []

        for worker in worker_detections:
            track_id = worker.get("track_id")

            if track_id is None:
                continue

            worker_equipment = [
                item for item in equipment_detections
                if item.get("worker_track_id") == track_id
                and item.get("confidence", 0)
                >= self.confidence_threshold
            ]

            equipment_classes = {
                item.get("class_name") for item in worker_equipment
            }

            if "helmet" not in equipment_classes:
                violations.append({
                    "track_id": track_id,
                    "violation_type": "NO_HELMET"
                })

            if "vest" not in equipment_classes:
                violations.append({
                    "track_id": track_id,
                    "violation_type": "NO_VEST"
                })

        return violations
