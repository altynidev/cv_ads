# Проверка MiVOLO: грузит модель и прогоняет один кадр из первого видео в sources/.
import glob
import os
import time

os.environ.setdefault("OPENCV_LOG_LEVEL", "ERROR")
import cv2

import config as C
from engine import _head_turn
from face_detector import FaceDetector
from mivolo_model import MiVOLO

print("Загружаю MiVOLO...")
model = MiVOLO()
print("Модель загружена.")

videos = sorted(glob.glob(os.path.join(C.SOURCES_DIR, "*.mp4")))
if not videos:
    print("Положи любое видео в папку sources/, чтобы проверить на людях.")
    raise SystemExit
cap = cv2.VideoCapture(videos[0])
cap.set(cv2.CAP_PROP_POS_FRAMES, int(cap.get(cv2.CAP_PROP_FRAME_COUNT) // 2))
ok, frame = cap.read()
min_size = max(C.MIN_FACE_SIZE, C.MIN_FACE_FRACTION * frame.shape[1])
boxes = [tuple(f[:4]) for f in FaceDetector(C.MIN_FACE_CONFIDENCE).detect(frame)
         if f[2] >= min_size and _head_turn(f[5]) <= C.MAX_HEAD_TURN]
boxes = sorted(boxes, key=lambda b: -b[2])[:C.MIVOLO_MAX_FACES]
model.predict(frame, boxes)                       # первый прогон медленнее (прогрев)
t = time.time()
results = model.predict(frame, boxes)
dt = time.time() - t
print(f"\n{os.path.basename(videos[0])}: лиц {len(results)}, {dt * 1000:.0f} мс ({dt * 1000 / max(len(results), 1):.0f} мс на человека)")
for (x, y, w, h), (age, p) in results.items():
    gender = "Woman" if p >= C.GENDER_THRESHOLD else "Man" if p <= 1 - C.GENDER_THRESHOLD else "?"
    print(f"  лицо x={x} ширина {w}px: {gender} ({p:.2f}), возраст {age:.0f}")
print("\nMiVOLO работает. Включи в config.py: GENDER_MODEL = \"mivolo\"")
