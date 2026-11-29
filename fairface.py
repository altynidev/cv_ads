# Возраст и пол моделью FairFace (ResNet34). Обучена на сбалансированном наборе лиц,
# включая детей (0-2, 3-9, 10-19 лет), поэтому, в отличие от InsightFace, умеет находить детей.
# Лицензия модели: CC-BY-4.0 (Karkkainen & Joo, 2021) — коммерческое использование разрешено с указанием авторов.
import os
import urllib.request

import cv2
import numpy as np
import onnxruntime as ort

MODEL_URL = "https://github.com/facefusion/facefusion-assets/releases/download/models-3.0.0/fairface.onnx"
RAW_PATH = os.path.join("models", "fairface.onnx")
MODEL_PATH = os.path.join("models", "fairface_logits.onnx")
LOGITS = "/model/model/fc/Gemm_output_0"     # 18 чисел: раса 0-6, пол 7-8, возраст 9-17

# Эталонные точки лица (глаза, нос, уголки рта) для выравнивания, размер 224x224
TEMPLATE = np.array([[0.34191607, 0.46157411], [0.65653393, 0.45983393], [0.50022500, 0.64050536],
                     [0.37097589, 0.82469196], [0.63151696, 0.82325089]], dtype=np.float32) * 224
AGE_MID = np.array([1, 6, 15, 25, 35, 45, 55, 65, 75], dtype=np.float32)   # середины групп 0-2, 3-9, ...
MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)


def ensure_model():
    """Скачивает модель (~85 МБ, один раз) и добавляет к ней выход с вероятностями."""
    if os.path.exists(MODEL_PATH):
        return
    import onnx
    os.makedirs("models", exist_ok=True)
    if not os.path.exists(RAW_PATH):
        print("Скачиваю модель FairFace (~85 МБ, один раз)...")
        urllib.request.urlretrieve(MODEL_URL, RAW_PATH)
    m = onnx.load(RAW_PATH)
    m.graph.output.append(onnx.helper.make_tensor_value_info(LOGITS, onnx.TensorProto.FLOAT, [1, 18]))
    onnx.save(m, MODEL_PATH)
    os.remove(RAW_PATH)
    print("Модель готова:", MODEL_PATH)


def softmax(z):
    e = np.exp(z - z.max())
    return e / e.sum()


class FairFace:
    def __init__(self):
        ensure_model()
        self.session = ort.InferenceSession(MODEL_PATH, providers=["CPUExecutionProvider"])

    def predict(self, frame, landmarks):
        """landmarks: 5 точек лица от детектора. Возвращает (возраст, вероятность что женщина 0..1)."""
        M = cv2.estimateAffinePartial2D(landmarks.astype(np.float32), TEMPLATE,
                                        method=cv2.RANSAC, ransacReprojThreshold=100)[0]
        if M is None:
            return None
        crop = cv2.warpAffine(frame, M, (224, 224), borderMode=cv2.BORDER_REPLICATE, flags=cv2.INTER_AREA)
        x = (crop[:, :, ::-1].astype(np.float32) / 255.0 - MEAN) / STD
        z = self.session.run([LOGITS], {"input": x.transpose(2, 0, 1)[None]})[0][0]
        p_gender = softmax(z[7:9])              # [мужчина, женщина]
        p_age = softmax(z[9:18])
        return float((p_age * AGE_MID).sum()), float(p_gender[1])
