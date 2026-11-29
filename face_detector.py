# Быстрый детектор лиц YuNet (встроен в OpenCV): ~10-30 мс на кадр на обычном процессоре
import os
import urllib.request

import cv2

MODEL_PATH = os.path.join("models", "face_detection_yunet_2023mar.onnx")
MODEL_URL = ("https://media.githubusercontent.com/media/opencv/opencv_zoo/main/"
             "models/face_detection_yunet/face_detection_yunet_2023mar.onnx")
DETECT_WIDTH = 1280  # кадр уменьшается до этой ширины перед поиском лиц (быстрее)


class FaceDetector:
    def __init__(self, score_threshold=0.7):
        if not os.path.exists(MODEL_PATH):
            os.makedirs("models", exist_ok=True)
            print("Скачиваю детектор лиц YuNet (~230 КБ)...")
            urllib.request.urlretrieve(MODEL_URL, MODEL_PATH)
        self.detector = cv2.FaceDetectorYN.create(MODEL_PATH, "", (320, 320), score_threshold)

    def detect(self, frame):
        """Возвращает список (x, y, w, h, уверенность, 5 точек лица) в координатах исходного кадра."""
        h, w = frame.shape[:2]
        k = min(1.0, DETECT_WIDTH / w)
        small = cv2.resize(frame, (int(w * k), int(h * k))) if k < 1 else frame
        self.detector.setInputSize((small.shape[1], small.shape[0]))
        _, faces = self.detector.detect(small)
        if faces is None:
            return []
        return [(int(f[0] / k), int(f[1] / k), int(f[2] / k), int(f[3] / k), float(f[-1]),
                 f[4:14].reshape(5, 2) / k) for f in faces]
