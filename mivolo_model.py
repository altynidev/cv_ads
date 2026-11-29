# MiVOLO v2 (SberDevices): пол и возраст по лицу И фигуре человека.
# Точнее FairFace, особенно когда лицо мелкое или чуть повёрнуто, но тяжелее (~29 млн параметров).
# Веса (~115 МБ) скачиваются с Hugging Face при первом запуске: https://huggingface.co/iitolstykh/mivolo_v2
# Установка зависимостей: install_mivolo.bat
import os
import sys
import types

import config as C

MODEL_ID = os.environ.get("MIVOLO_PATH", "iitolstykh/mivolo_v2")   # можно указать локальную папку с моделью


def _stub_ultralytics():
    """Код MiVOLO импортирует детектор YOLO (пакет ultralytics), но мы ищем лица своим YuNet.
    Подставляем пустышку, чтобы не ставить тяжёлый ultralytics (он ещё и конфликтует с нашим OpenCV)."""
    try:
        import ultralytics  # noqa: F401  — если вдруг установлен, используем настоящий
        return
    except ImportError:
        pass
    for name, attrs in {"ultralytics": ["YOLO"], "ultralytics.engine": [], "ultralytics.engine.results": ["Results"],
                        "ultralytics.utils": [], "ultralytics.utils.plotting": ["Annotator", "colors"]}.items():
        module = types.ModuleType(name)
        for attr in attrs:
            setattr(module, attr, type(attr, (), {}))
        sys.modules[name] = module


def _face_crop(frame, x, y, w, h, scale=1.3):
    """Лицо чуть шире рамки YuNet (с волосами и подбородком) — так режет детектор, на котором учили MiVOLO."""
    H, W = frame.shape[:2]
    cx, cy, half_w, half_h = x + w / 2, y + h / 2, w * scale / 2, h * scale / 2
    return frame[max(0, int(cy - half_h)):min(H, int(cy + half_h)), max(0, int(cx - half_w)):min(W, int(cx + half_w))]


def _body_crop(frame, box, all_faces):
    """Фигуру отдельно не ищем: берём область под лицом по пропорциям тела.
    Как в оригинальном MiVOLO, все лица внутри закрашиваем чёрным: лицо модель получает отдельно,
    а чужие лица в кадре фигуры только путают."""
    x, y, w, h = box
    H, W = frame.shape[:2]
    x0, x1 = max(0, int(x - 1.2 * w)), min(W, int(x + 2.2 * w))
    y0, y1 = max(0, int(y - 0.4 * h)), min(H, int(y + 7.0 * h))
    body = frame[y0:y1, x0:x1].copy()
    for fx, fy, fw, fh in all_faces:
        body[max(0, fy - y0):max(0, fy + fh - y0), max(0, fx - x0):max(0, fx + fw - x0)] = 0
    return body


class MiVOLO:
    def __init__(self):
        _stub_ultralytics()
        import torch
        from transformers import AutoConfig, AutoImageProcessor, AutoModelForImageClassification

        self.torch = torch
        self.config = AutoConfig.from_pretrained(MODEL_ID, trust_remote_code=True)
        self.model = AutoModelForImageClassification.from_pretrained(
            MODEL_ID, trust_remote_code=True, torch_dtype=torch.float32).eval()
        self.processor = AutoImageProcessor.from_pretrained(MODEL_ID, trust_remote_code=True)
        labels = {int(k): str(v).lower() for k, v in self.config.gender_id2label.items()}
        self.female_ids = {k for k, v in labels.items() if v.startswith(("f", "w"))}   # female / woman

    def predict(self, frame, boxes, all_faces=None):
        """boxes: лица (x, y, w, h), которые нужно оценить; all_faces: все лица кадра (их закрашиваем на фигурах).
        Возвращает {box: (возраст, вероятность «женщина»)}."""
        if not boxes:
            return {}
        all_faces = all_faces or boxes
        faces = [_face_crop(frame, *b) for b in boxes]
        bodies = [_body_crop(frame, b, all_faces) for b in boxes]
        with self.torch.no_grad():
            faces_in = self.processor(images=faces)["pixel_values"].to(self.model.dtype)
            bodies_in = self.processor(images=bodies)["pixel_values"].to(self.model.dtype)
            out = self.model(faces_input=faces_in, body_input=bodies_in)
        results = {}
        for i, box in enumerate(boxes):
            age = float(out.age_output[i])
            prob = float(out.gender_probs[i])                 # уверенность в выбранном поле
            female = int(out.gender_class_idx[i]) in self.female_ids
            results[box] = (age, prob if female else 1 - prob)
        return results
