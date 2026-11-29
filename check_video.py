# Проверка качества распознавания на видео: сохраняет кадры с подписями в папку check/.
# Запуск:  python check_video.py sources\3.mp4        (модель берётся из config.py, GENDER_MODEL)
#          python check_video.py sources\3.mp4 8      (8 кадров вместо 6)
import os
import sys

os.environ.setdefault("OPENCV_LOG_LEVEL", "ERROR")
import cv2
import numpy as np

import config as C
from engine import _head_turn
from face_detector import FaceDetector

path = sys.argv[1]
count = int(sys.argv[2]) if len(sys.argv) > 2 else 6
detector = FaceDetector(C.MIN_FACE_CONFIDENCE)
if C.GENDER_MODEL == "mivolo":
    from mivolo_model import MiVOLO
    model = MiVOLO()
    def classify(frame, faces):
        boxes = [tuple(f[:4]) for f in faces]
        res = model.predict(frame, boxes, boxes)
        return [res[b] for b in boxes]
else:
    from fairface import FairFace
    model = FairFace()
    def classify(frame, faces):
        return [model.predict(frame, f[5]) or (0, 0.5) for f in faces]

os.makedirs("check", exist_ok=True)
name = os.path.splitext(os.path.basename(path))[0]
cap = cv2.VideoCapture(path)
total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
women = men = unsure = 0
for n, i in enumerate(np.linspace(0, total - 2, count).astype(int)):
    cap.set(cv2.CAP_PROP_POS_FRAMES, int(i))
    ok, frame = cap.read()
    if not ok:
        continue
    min_size = max(C.MIN_FACE_SIZE, C.MIN_FACE_FRACTION * frame.shape[1])
    faces = [f for f in detector.detect(frame) if f[2] >= min_size and _head_turn(f[5]) <= C.MAX_HEAD_TURN]
    scale = frame.shape[1] / 1280
    for (x, y, w, h, *_), (age, p) in zip(faces, classify(frame, faces)):
        if p >= C.GENDER_THRESHOLD:
            label, color = "Woman", (91, 24, 194); women += 1
        elif p <= 1 - C.GENDER_THRESHOLD:
            label, color = "Man", (216, 78, 29); men += 1
        else:
            label, color = "?", (150, 150, 150); unsure += 1
        if age < C.KIDS_MAX_AGE:
            label, color = "Child", (0, 145, 217)
        thick = max(2, int(2 * scale))
        cv2.rectangle(frame, (x, y), (x + w, y + h), color, thick)
        cv2.putText(frame, f"{label} {age:.0f}", (x, y - int(8 * scale)), cv2.FONT_HERSHEY_SIMPLEX,
                    0.7 * scale, color, thick)
    out = os.path.join("check", f"{name}_{C.GENDER_MODEL}_{n + 1}.jpg")
    cv2.imwrite(out, cv2.resize(frame, (1600, int(1600 * frame.shape[0] / frame.shape[1]))))
print(f"Готово: папка check\\, файлы {name}_{C.GENDER_MODEL}_*.jpg")
print(f"Лиц: женщины {women}, мужчины {men}, не уверен {unsure}. Открой картинки и сравни подписи с людьми.")
