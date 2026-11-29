# Движок: камера -> лица -> люди -> выбор рекламы -> статистика.
# Работает в отдельном потоке; веб-сервер (server.py) только читает его состояние и передаёт команды.
import os
import random
import threading
import time
from statistics import mean
import uuid
from collections import deque

import cv2

import config as C
import db
import log
import rules
from face_detector import FaceDetector
from fairface import FairFace
from genderage import GenderAge
from tracker import CentroidTracker, age_to_group
from video_source import VideoSource



# ---------------------------------------------------------------- Анализ лиц

def _head_turn(lm):
    """Насколько голова повёрнута вбок: смещение носа от середины глаз в долях расстояния между глазами."""
    left_eye, right_eye, nose = lm[0], lm[1], lm[2]
    eyes = max(abs(right_eye[0] - left_eye[0]), 1)
    return abs(nose[0] - (left_eye[0] + right_eye[0]) / 2) / eyes


def _look(frame, x, y, w, h):
    """«Внешний вид» человека: цвета одежды под лицом (гистограмма HSV).
    Нужен трекеру, чтобы в толпе не перепутать соседей. Ничего не сохраняется."""
    H, W = frame.shape[:2]
    x0, x1 = max(0, int(x - 0.5 * w)), min(W, int(x + 1.5 * w))
    y0, y1 = min(H - 1, int(y + 1.3 * h)), min(H, int(y + 3.5 * h))
    roi = frame[y0:y1, x0:x1]
    if roi.size == 0:
        return None
    hsv = cv2.cvtColor(cv2.resize(roi, (32, 32)), cv2.COLOR_BGR2HSV)
    hist = cv2.calcHist([hsv], [0, 1], None, [12, 6], [0, 180, 0, 256])
    return cv2.normalize(hist, hist).flatten()


class FaceAnalyzer(threading.Thread):
    """Фоновый поток: анализирует самый свежий кадр. Старые кадры пропускаются, задержка не копится."""

    def __init__(self, tracker, tracker_lock):
        super().__init__(daemon=True)
        self.tracker, self.tracker_lock = tracker, tracker_lock
        self.detector = FaceDetector(C.MIN_FACE_CONFIDENCE)
        self.mivolo = None
        if C.GENDER_MODEL == "mivolo":
            try:
                from mivolo_model import MiVOLO                 # грузим, только если выбрана (тяжёлая)
                self.mivolo = MiVOLO()
                log.info("Модель пола и возраста: MiVOLO")
            except Exception as e:                              # не установлена / нет интернета -> не падаем
                log.error(f"MiVOLO не запустилась ({type(e).__name__}: {e}). Работаю на FairFace. "
                          f"Запусти install_mivolo.bat")
        self.fairface = None if self.mivolo else FairFace()
        self.insight = GenderAge() if C.USE_INSIGHTFACE and not self.mivolo else None
        self.lock = threading.Lock()
        self.frame, self.faces, self.result_id = None, [], 0
        self.cycle = 0.1             # сколько секунд занимает один анализ (среднее)

    def analyze(self, frame):
        """Найти лица -> сопоставить с людьми (трекер) -> оценить пол/возраст тех, кому оценок ещё мало.
        Тяжёлая модель тратит время в первую очередь на новых людей, а не на тех, про кого уже всё ясно."""
        min_size = max(C.MIN_FACE_SIZE, C.MIN_FACE_FRACTION * frame.shape[1])
        found = [f for f in self.detector.detect(frame)
                 if f[2] >= min_size and _head_turn(f[5]) <= C.MAX_HEAD_TURN]
        dets = [((x + w // 2, y + h // 2), (x, y, w, h), None, None, _look(frame, x, y, w, h))
                for x, y, w, h, *_ in found]
        with self.tracker_lock:
            tracks = self.tracker.update(dets, frame.shape[1])

        if self.mivolo:
            enough, limit = C.MIVOLO_ENOUGH_VOTES, C.MIVOLO_MAX_FACES
        else:
            enough, limit = C.HISTORY, len(found)
        # кому нужна оценка: новым (мало оценок) и, реже, уже известным — перепроверка, что под номером тот же человек
        now = time.time()
        need = [(t, f) for t, f in zip(tracks, found)
                if t.votes < enough or now - t.last_vote > C.RECHECK_SEC]
        need = sorted(need, key=lambda tf: (tf[0].votes >= enough, tf[0].votes, tf[0].last_vote, -tf[1][2]))[:limit]

        if self.mivolo and need:
            results = self.mivolo.predict(frame, [tuple(f[:4]) for _, f in need], [tuple(f[:4]) for f in found])
            votes = [(t, results[tuple(f[:4])]) for t, f in need]
        else:
            votes = []
            for t, (x, y, w, h, conf, landmarks) in need:
                ff = self.fairface.predict(frame, landmarks)    # возраст (умеет детей) + пол
                if ff is None:
                    continue
                age, p_female = ff
                if self.insight:                                # второе мнение о поле
                    p_female = (p_female + self.insight.predict(frame, x, y, w, h)[1]) / 2
                votes.append((t, (age, p_female)))
        with self.tracker_lock:
            for t, (age, p_female) in votes:
                if self.mivolo and t.votes >= 1 and abs(p_female - mean(t.p_female)) > C.SPLIT_GENDER_DIFF:
                    # модель уверенно видит другой пол -> трекер перепутал людей: заводим нового
                    new = self.tracker.split(t, t.look)
                    tracks = [new if x is t else x for x in tracks]
                    t = new
                t.vote(age, p_female)
        return tracks                                            # без оценки рамка подписана «Analyzing...»

    def submit(self, frame):
        with self.lock:
            self.frame = frame

    def run(self):
        last_error = None
        while True:
            with self.lock:
                frame, self.frame = self.frame, None
            if frame is None:
                time.sleep(0.005)
                continue
            started = time.time()
            try:
                faces = self.analyze(frame)
            except Exception as e:                              # одна ошибка не должна останавливать анализ
                msg = f"Ошибка анализа кадра: {type(e).__name__}: {e}"
                if msg != last_error:                           # не засыпаем терминал одной и той же ошибкой
                    log.error(msg)
                    last_error = msg
                faces = []
            with self.lock:
                self.faces, self.result_id = faces, self.result_id + 1
                self.cycle = 0.7 * self.cycle + 0.3 * (time.time() - started)

    def latest(self):
        with self.lock:
            return self.faces, self.result_id


# ---------------------------------------------------------------- Библиотека роликов

def load_library():
    """videos/<категория>/*.mp4 -> {категория: [ролик, ...]}"""
    lib = {}
    for cat in C.CATEGORIES:
        folder = os.path.join(C.ADS_DIR, cat)
        os.makedirs(folder, exist_ok=True)
        ads = []
        for name in sorted(os.listdir(folder)):
            if not name.lower().endswith((".mp4", ".webm", ".mov", ".m4v")):
                continue
            path = os.path.join(folder, name)
            cap = cv2.VideoCapture(path)
            fps = cap.get(cv2.CAP_PROP_FPS) or 25
            frames = cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0
            cap.release()
            words = os.path.splitext(name)[0].replace("_", " ").replace("-", " ").split()
            title = " ".join(w[:1].upper() + w[1:] for w in words)     # Lay's, PS5 и т.п. не портятся
            ads.append({"id": f"{cat}/{name}", "file": name, "category": cat, "title": title,
                        "url": f"/ads/{cat}/{name}", "duration": round(frames / fps, 2) if frames else 15.0})
        lib[cat] = ads
    return lib


# ---------------------------------------------------------------- Движок

class Engine(threading.Thread):
    def __init__(self):
        super().__init__(daemon=True)
        self.lock = threading.Lock()
        self.conn = db.connect()
        self.library = load_library()
        self.counts = db.impressions_today(self.conn)   # показы сегодня -> ротация
        self.tracker = CentroidTracker()
        self.analyzer = FaceAnalyzer(self.tracker, self.lock)
        self.departed = []           # (время ухода, категория, served) — ушли во время текущего ролика
        self.source = C.CAMERA_SOURCE
        self.ready = None            # открытый в фоне новый источник, ждёт подмены
        self.switching = False
        self.pending_manual = None
        self.ended_ad_id = None
        self.source_error = None
        self.muted = False
        self.current = None          # текущий ролик
        self.last_decision = {"category": "general", "reason": "start", "comp": {}}
        self.jpeg, self.jpeg_id = None, 0
        self.faces_ui = []           # рамки лиц для интерфейса (доли от кадра)
        self.people = []             # для интерфейса: люди в кадре
        self.visitors_today = self._count_visitors_today()
        self.events, self.event_id = deque(maxlen=100), 0   # лента событий для интерфейса
        self.source_info = ""
        self.cap = self._open_source(self.source, initial=True)   # открываем сразу, чтобы показать в шапке

    # ---- команды из интерфейса (выполняются в потоке движка)
    def set_source(self, source):
        """Новый источник открывается в фоне: пока он подключается, работает старый."""
        if self.switching:
            return
        self.switching = True
        threading.Thread(target=self._open_async, args=(source,), daemon=True).start()

    def _open_async(self, source):
        cap = self._open_source(source)
        if cap:
            self.ready = (cap, source)
        self.switching = False

    def play_manual(self, ad_id):
        self.pending_manual = ad_id

    def screen_ended(self, ad_id):
        self.ended_ad_id = ad_id

    def set_muted(self, muted):
        self.muted = bool(muted)

    # ---- состояние для интерфейса
    def state(self):
        with self.lock:
            present = self.tracker.present()
            return {
                "server_time": time.time(),
                "ad": self.current,
                "muted": self.muted,
                "fade_ms": C.FADE_MS,
                "decision": self.last_decision,
                "reason_text": rules.REASON_TEXT.get(self.last_decision["reason"], ""),
                "people_now": len(present),
                "now": {cat: sum(1 for t in present if t.category == cat) for cat in
                        ["women", "men", "kids", "unknown"]},
                "visitors_today": self.visitors_today,
                "source": str(self.source),
                "source_error": self.source_error,
                "switching": self.switching,
                "events": list(self.events)[-60:],
            }

    # ---- выбор и запуск ролика
    def _viewers(self):
        """Все, кого видели за время текущего ролика, с весами (новые зрители важнее)."""
        since = self.current["started_at"] if self.current else 0
        viewers = []
        for t in self.tracker.tracks.values():
            if t.confirmed and t.last_seen >= since:
                w = C.WEIGHT_SERVED if t.served else C.WEIGHT_NEW
                if not t.is_present:
                    w *= C.WEIGHT_LEFT
                viewers.append(rules.Viewer(t.category, w, t.served))
        for left_at, cat, served in self.departed:
            if left_at >= since:
                viewers.append(rules.Viewer(cat, (C.WEIGHT_SERVED if served else C.WEIGHT_NEW) * C.WEIGHT_LEFT, served))
        return viewers

    def _pick(self, category):
        """Ролик категории, который сегодня показывали меньше всего; не тот же, что только что шёл."""
        ads = self.library.get(category) or self.library.get("general") or \
            [a for lst in self.library.values() for a in lst]
        if not ads:
            return None
        last = self.current["id"] if self.current else None
        options = [a for a in ads if a["id"] != last] or ads
        low = min(self.counts.get(a["id"], 0) for a in options)
        return random.choice([a for a in options if self.counts.get(a["id"], 0) == low])

    def _start(self, ad, category, reason, comp):
        self.counts[ad["id"]] = self.counts.get(ad["id"], 0) + 1
        with self.lock:
            self.current = dict(ad, uid=uuid.uuid4().hex, started_at=time.time() + C.FADE_MS / 1000,
                                shown_for=category, reason=reason)
            self.last_decision = {"category": category, "reason": reason, "comp": comp}
            self.departed = []
        db.log_impression(self.conn, ad["id"], category, reason, comp)
        if reason != "manual":                    # кто получил рекламу своей категории
            for t in self.tracker.tracks.values():
                if t.confirmed and t.category == category:
                    t.served = True
        shown = ad["category"] if reason == "manual" else category
        log.ad(ad["title"], shown, reason, comp)
        self._event("ad", title=ad["title"], category=shown, reason=reason,
                    comp={k: v for k, v in comp.items() if v})

    def _schedule(self):
        if self.pending_manual:
            ad_id, self.pending_manual = self.pending_manual, None
            ad = next((a for lst in self.library.values() for a in lst if a["id"] == ad_id), None)
            if ad:
                self._start(ad, ad["category"], "manual", {})
            return
        cur = self.current
        ended = cur is None or self.ended_ad_id == cur["uid"] or \
            time.time() > cur["started_at"] + cur["duration"] + C.AD_END_GRACE_SEC
        if not ended:
            return
        self.ended_ad_id = None
        category, reason, comp = rules.decide(self._viewers(), cur["shown_for"] if cur else None)
        ad = self._pick(category)
        if ad:
            self._start(ad, category, reason, comp)

    def _event(self, kind, **data):
        with self.lock:
            self.event_id += 1
            self.events.append({"id": self.event_id, "ts": time.time(), "type": kind, **data})

    # ---- статистика посетителей
    def _count_visitors_today(self):
        return self.conn.execute("SELECT COUNT(*) FROM visitors WHERE day=?", (db.today(),)).fetchone()[0]

    def _record(self, t):
        if t.visitor_id is None and t.confirmed:
            args = (t.category, t.gender or "Unknown", age_to_group(t.age), round(t.age, 1))
            t.visitor_id = db.start_visitor(self.conn, t.first_seen, *args)
            self.visitors_today += 1
            group = age_to_group(t.age)
            log.visitor_in(t.id, t.category, "до 13 лет" if group == "kids" else f"{C.GROUP_LABELS[group]} лет")
            self._event("in", vid=t.id, category=t.category, age=C.GROUP_LABELS[group])

    def _finish(self, t):
        if t.visitor_id is not None:
            db.finish_visitor(self.conn, t.visitor_id, t.last_seen, round(t.dwell, 1),
                              t.category, t.gender or "Unknown", age_to_group(t.age), round(t.age, 1), t.served)
            self.departed.append((t.last_seen, t.category, t.served))
            log.visitor_out(t.id, t.category, t.dwell, t.served)
            self._event("out", vid=t.id, category=t.category, dwell=round(t.dwell), served=bool(t.served))

    # ---- картинка для интерфейса
    def _render(self, frame, tracks):
        """Картинка камеры для интерфейса. Рамки и подписи рисует браузер (так они переводятся)."""
        H, W = frame.shape[:2]
        k = C.PREVIEW_WIDTH / W
        img = cv2.resize(frame, (C.PREVIEW_WIDTH, int(H * k)))
        faces = []
        now = time.time()
        for t in tracks:
            x, y, w, h = t.box
            dt = min(now - t.last_seen, 1.0)                     # пока ждём анализ — двигаем рамку за человеком
            x, y = x + t.velocity[0] * dt, y + t.velocity[1] * dt
            if C.BLUR_FACES:
                bx, by, bw, bh = [int(v * k) for v in t.box]
                x0, y0 = max(0, bx), max(0, by)
                roi = img[y0:by + bh, x0:bx + bw]
                if roi.size:
                    small = cv2.resize(roi, (8, 8), interpolation=cv2.INTER_LINEAR)
                    img[y0:by + bh, x0:bx + bw] = cv2.resize(small, (roi.shape[1], roi.shape[0]),
                                                             interpolation=cv2.INTER_NEAREST)
            faces.append({"x": x / W, "y": y / H, "w": w / W, "h": h / H, "id": t.id,
                          "confirmed": t.confirmed, "category": t.category if t.confirmed else None,
                          "age": C.GROUP_LABELS.get(age_to_group(t.age), "") if t.votes else ""})
        ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 80])
        if ok:
            with self.lock:
                self.jpeg, self.jpeg_id = buf.tobytes(), self.jpeg_id + 1
                self.faces_ui = faces

    def _open_source(self, source, initial=False):
        cap = VideoSource(source)
        if not cap.isOpened():
            self.source_error = f"Cannot open source: {source}"
            self.source_info = f"{log.COLORS['err']}не открылся: {source}{log.RESET}"
            if not initial:
                log.error(f"Не удалось открыть источник: {source}")
                self._event("error", source=str(source))
            return None
        self.source_error = None
        self.source_info = cap.info()
        if not initial:
            log.info(f"Источник видео: {self.source_info}")
            self._event("source", source=str(source))
        return cap

    # ---- основной цикл
    def run(self):
        self.analyzer.start()
        cap = self.cap
        last_id, visible, last_render = 0, [], 0
        while True:
            if self.ready:                                 # новый источник готов -> подменяем
                (new, src), self.ready = self.ready, None
                old, cap, self.source = cap, new, src
                if old:
                    threading.Thread(target=old.release, daemon=True).start()
                with self.lock:                              # люди из старого источника "ушли"
                    self.tracker.removed += list(self.tracker.tracks.values())
                    self.tracker.tracks.clear()
                    visible = []
                while self.tracker.removed:
                    self._finish(self.tracker.removed.pop())
            self._schedule()

            if cap is None:
                time.sleep(0.2)
                continue
            ok, frame = cap.read()
            if not ok:
                self.source_error = "No frames from source"
                time.sleep(0.2)
                continue
            if cap.mirror:
                frame = cv2.flip(frame, 1)

            self.analyzer.submit(frame)
            tracks, rid = self.analyzer.latest()
            if rid != last_id:
                last_id = rid
                visible = list(tracks)                          # трекинг уже сделан в потоке анализа
                for t in visible:
                    self._record(t)
                with self.lock:
                    removed, self.tracker.removed = self.tracker.removed, []
                for t in removed:
                    self._finish(t)
                visible = [t for t in visible if t.box]

            if time.time() - last_render >= 1 / C.PREVIEW_FPS:
                last_render = time.time()
                keep = max(0.5, 1.5 * self.analyzer.cycle)   # медленная модель -> рамка держится до следующего анализа
                fresh = [t for t in visible if time.time() - t.last_seen < keep]
                self._render(frame, fresh)
