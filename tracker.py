# Трекинг по центрам лиц: один человек = один трек, оценки накапливаются и усредняются
import time
from statistics import mean, median

import cv2

import config as C


def age_to_group(age):
    for name, lo, hi in C.AGE_GROUPS:
        if lo <= age < hi:
            return name
    return C.AGE_GROUPS[-1][0]


class Track:
    """Один человек в кадре и все оценки его возраста/пола."""

    def __init__(self, track_id, center):
        self.id = track_id
        self.center = center
        self.box = None
        self.look = None         # цвета одежды (для сопоставления в толпе)
        self.sbox = None             # сглаженная рамка (только для отображения)
        self.velocity = (0.0, 0.0)   # px/с, чтобы предсказать, где лицо будет в следующем кадре
        self.ages = []
        self.p_female = []       # вероятность «женщина» в каждом анализе
        self.first_seen = self.last_seen = time.time()
        self.visitor_id = None   # id записи в базе (после подтверждения)
        self.served = False      # уже видел рекламу своей категории

    def add(self, center, box, age, p_female, look=None):
        dt = time.time() - self.last_seen
        if self.box and 0 < dt < 1.5:
            v = ((center[0] - self.center[0]) / dt, (center[1] - self.center[1]) / dt)
            self.velocity = (0.5 * self.velocity[0] + 0.5 * v[0], 0.5 * self.velocity[1] + 0.5 * v[1])
        if look is not None:
            self.look = look if self.look is None else 0.7 * self.look + 0.3 * look
        self.center, self.box = center, box
        # сглаженная рамка для экрана: убирает дрожание размера и позиции от кадра к кадру
        a = C.BOX_SMOOTHING
        self.sbox = box if self.sbox is None else tuple(a * o + (1 - a) * n for o, n in zip(self.sbox, box))
        self.ages = (self.ages + [age])[-C.HISTORY:]
        self.p_female = (self.p_female + [p_female])[-C.HISTORY:]
        self.last_seen = time.time()

    @property
    def confirmed(self):
        """Засчитан, если накопилось MIN_VOTES оценок и человек виден хотя бы CONFIRM_SEC."""
        return len(self.ages) >= C.MIN_VOTES and self.last_seen - self.first_seen >= C.CONFIRM_SEC

    @property
    def age(self):
        return median(self.ages)

    @property
    def is_kid(self):
        return self.age < C.KIDS_MAX_AGE

    @property
    def gender(self):
        """Среднее по всем оценкам. Если около 50/50 — пол неизвестен (None)."""
        p = mean(self.p_female)
        if p >= C.GENDER_THRESHOLD:
            return "Woman"
        if p <= 1 - C.GENDER_THRESHOLD:
            return "Man"
        return None

    @property
    def category(self):
        """Категория рекламы для этого человека: kids / women / men / unknown."""
        if self.is_kid:
            return "kids"
        return {"Woman": "women", "Man": "men"}.get(self.gender, "unknown")

    @property
    def dwell(self):
        return self.last_seen - self.first_seen

    @property
    def is_present(self):
        return time.time() - self.last_seen < C.PRESENCE_SEC


class CentroidTracker:
    def __init__(self):
        self.tracks = {}
        self.next_id = 1
        self.removed = []        # ушедшие треки, их забирает движок для записи в базу

    def update(self, detections, frame_width=1280):
        """detections: список (center, box, age, p_female, look). Возвращает треки в том же порядке."""
        now = time.time()
        for i, t in list(self.tracks.items()):
            if now - t.last_seen >= C.TRACK_TTL_SEC:
                self.removed.append(self.tracks.pop(i))

        # все пары «лицо — трек», которые могут быть одним человеком; потом от самых похожих к менее похожим.
        # Учитываем: куда человек двигался (скорость), размер лица и цвета одежды.
        max_dist = C.TRACK_MAX_DISTANCE * frame_width
        pairs = []
        for di, (center, box, _, _, look) in enumerate(detections):
            limit = max(max_dist, 1.5 * box[2])                  # крупное (близкое) лицо двигается в кадре быстрее
            for tid, t in self.tracks.items():
                if t.box and not 0.6 < box[2] / max(t.box[2], 1) < 1.6:
                    continue                                     # лицо другого размера -> другой человек
                dt = min(now - t.last_seen, 1.0)
                px, py = t.center[0] + t.velocity[0] * dt, t.center[1] + t.velocity[1] * dt
                dist = ((px - center[0]) ** 2 + (py - center[1]) ** 2) ** 0.5
                if dist >= limit:
                    continue
                diff = 0.0
                if look is not None and t.look is not None:
                    diff = cv2.compareHist(t.look, look, cv2.HISTCMP_BHATTACHARYYA)
                    if diff > C.TRACK_MAX_LOOK_DIFF:
                        continue                                 # другая одежда -> другой человек
                pairs.append((dist / limit + diff, di, tid))
        match, used = {}, set()
        for _, di, tid in sorted(pairs):
            if di not in match and tid not in used:
                match[di] = tid
                used.add(tid)

        updated = []
        for di, (center, box, age, p_female, look) in enumerate(detections):
            tid = match.get(di)
            if tid is None:                                      # никого рядом -> новый человек
                tid = self.next_id
                self.next_id += 1
                self.tracks[tid] = Track(tid, center)
            track = self.tracks[tid]
            track.add(center, box, age, p_female, look)
            updated.append(track)
        return updated

    def present(self):
        """Распознанные люди, которые сейчас перед камерой."""
        return [t for t in self.tracks.values() if t.confirmed and t.is_present]
