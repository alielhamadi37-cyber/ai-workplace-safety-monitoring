import cv2


class FrameProcessor:
    def __init__(self, frame):
        self.frame = frame

    def get_dimensions(self):
        height, width = self.frame.shape[:2]
        return {"width": width, "height": height}

    def resize(self, width=640):
        height, original_width = self.frame.shape[:2]
        ratio = width / original_width
        new_height = int(height * ratio)
        return cv2.resize(self.frame, (width, new_height))
