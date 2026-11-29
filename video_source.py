# Единый вход для любого источника видео. Остальной код не знает, откуда идут кадры.
#   0, 1, 2...                 -> веб-камера (встроенная / USB)
#   "people.mp4"               -> видеофайл, проигрывается в реальном времени, по кругу
#   "rtsp://user:pass@IP/..."  -> IP-камера (как в аэропорту)
import os
import time

import cv2

import config as C


class VideoSource:
    def __init__(self, source):
        self.source = source
        self.is_webcam = isinstance(source, int)
        self.is_stream = isinstance(source, str) and source.lower().startswith(("rtsp://", "http://", "https://"))
        self.is_file = isinstance(source, str) and not self.is_stream

        self.cap = None
        if self.is_webcam and os.name == "nt":
            # DirectShow открывает веб-камеру за доли секунды (стандартный драйвер Windows — до 5-10 с)
            self.cap = cv2.VideoCapture(source, cv2.CAP_DSHOW)
            if self.cap.isOpened():
                self.cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
            else:
                self.cap = None
        if self.cap is None:
            self.cap = cv2.VideoCapture(source)
        if self.is_webcam and C.CAMERA_WIDTH:
            self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, C.CAMERA_WIDTH)    # камера возьмёт ближайшее, что умеет
            self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, C.CAMERA_HEIGHT)
        if self.is_stream:
            self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)                   # не копить старые кадры -> меньше задержка
        self.fps = self.cap.get(cv2.CAP_PROP_FPS) or 25
        self.t0, self.n = time.time(), 0

    def isOpened(self):
        return self.cap.isOpened()

    @property
    def mirror(self):
        return self.is_webcam and C.MIRROR_WEBCAM          # веб-камеру показываем как зеркало

    def read(self):
        if not self.is_file:
            return self.cap.read()                          # живой источник: всегда самый свежий кадр

        # Видеофайл ведёт себя как живая камера: идёт в реальном времени,
        # а если обработка не успевает — лишние кадры пропускаются, а не копятся.
        target = int((time.time() - self.t0) * self.fps)
        while self.n < target:
            if not self.cap.grab():
                break
            self.n += 1
        wait = self.t0 + self.n / self.fps - time.time()
        if wait > 0:
            time.sleep(wait)
        ok, frame = self.cap.read()
        self.n += 1
        if not ok and C.LOOP_VIDEO_FILE:                     # файл закончился -> сначала
            self.cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
            self.t0, self.n = time.time(), 0
            ok, frame = self.cap.read()
        return ok, frame

    def info(self):
        w = int(self.cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        h = int(self.cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        kind = "веб-камера" if self.is_webcam else "IP-камера" if self.is_stream else "видеофайл"
        return f"{kind} {self.source} · {w}x{h} · {self.fps:.0f} fps"

    def release(self):
        self.cap.release()
