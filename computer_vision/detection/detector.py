from pathlib import Path
from ultralytics import YOLO


class Detector:
    def __init__(self, model_path):
        self.model_path = Path(model_path)

        if not self.model_path.exists():
            raise FileNotFoundError(
                f"Modele YOLO introuvable : {self.model_path}"
            )

        self.model = YOLO(str(self.model_path))

    def detect(self, frame, confidence=0.5):
        results = self.model.predict(
            source=frame,
            conf=confidence,
            verbose=False
        )
        return results[0]
