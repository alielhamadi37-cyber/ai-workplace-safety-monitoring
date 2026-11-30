import time


class Tracker:
    def __init__(self):
        self.tracks = {}

    def update(self, detections):
        current_time = time.time()

        for detection in detections:
            track_id = detection["track_id"]

            if track_id not in self.tracks:
                self.tracks[track_id] = {
                    "first_seen": current_time,
                    "last_seen": current_time,
                }
            else:
                self.tracks[track_id]["last_seen"] = current_time

        return self.tracks

    def get_duration(self, track_id):
        if track_id not in self.tracks:
            return 0

        track = self.tracks[track_id]
        return track["last_seen"] - track["first_seen"]
