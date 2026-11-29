# Определение пола и возраста моделью InsightFace (genderage.onnx) через onnxruntime.
# Модель обычно точнее встроенной в DeepFace и работает намного быстрее (без TensorFlow).
# ВАЖНО: модели InsightFace разрешены только для некоммерческого/исследовательского использования.
# Для коммерческого внедрения нужна лицензия или другая модель.
import os
import urllib.request
import zipfile

import cv2
import numpy as np
import onnxruntime as ort

MODEL_PATH = os.path.join("models", "genderage.onnx")
MODEL_ZIP_URL = "https://github.com/deepinsight/insightface/releases/download/v0.7/buffalo_l.zip"
INPUT_SIZE = 96


def ensure_model():
    """Скачивает модель при первом запуске (архив ~280 МБ, из него берём один файл ~1.3 МБ)."""
    if os.path.exists(MODEL_PATH):
        return
    os.makedirs("models", exist_ok=True)
    zip_path = os.path.join("models", "buffalo_l.zip")
    print("Скачиваю модель пола/возраста (~280 МБ, один раз)...")
    urllib.request.urlretrieve(MODEL_ZIP_URL, zip_path)
    with zipfile.ZipFile(zip_path) as z:
        with z.open("genderage.onnx") as src, open(MODEL_PATH, "wb") as dst:
            dst.write(src.read())
    os.remove(zip_path)
    print("Модель готова:", MODEL_PATH)


class GenderAge:
    def __init__(self):
        ensure_model()
        self.session = ort.InferenceSession(MODEL_PATH, providers=["CPUExecutionProvider"])
        self.input_name = self.session.get_inputs()[0].name

    def predict(self, frame, x, y, w, h):
        """frame: BGR-кадр, (x, y, w, h): рамка лица. Возвращает (age, p_female)."""
        # Вырезаем квадрат вокруг лица с запасом 1.5x и сжимаем до 96x96 — так модель обучали
        cx, cy = x + w / 2, y + h / 2
        scale = INPUT_SIZE / (max(w, h) * 1.5)
        M = np.array([[scale, 0, INPUT_SIZE / 2 - cx * scale],
                      [0, scale, INPUT_SIZE / 2 - cy * scale]], dtype=np.float32)
        crop = cv2.warpAffine(frame, M, (INPUT_SIZE, INPUT_SIZE), borderValue=0.0)

        blob = cv2.dnn.blobFromImage(crop, 1.0, (INPUT_SIZE, INPUT_SIZE), (0, 0, 0), swapRB=True)
        pred = self.session.run(None, {self.input_name: blob})[0][0]   # [женщина, мужчина, возраст/100]

        scores = np.exp(pred[:2] - pred[:2].max())
        scores = scores / scores.sum()
        return float(pred[2] * 100), float(scores[0])     # (возраст, вероятность «женщина» 0..1)
