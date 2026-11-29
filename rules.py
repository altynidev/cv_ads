# Правила выбора категории рекламы по аудитории. Чистая логика, без камеры и видео — легко проверить.
import random
from dataclasses import dataclass

import config as C


@dataclass
class Viewer:
    category: str      # "kids", "women", "men" или "unknown" (взрослый, пол не определён)
    weight: float      # насколько этот человек важен для выбора (новые зрители важнее)
    served: bool = False   # уже видел рекламу своей категории


def decide(viewers, last_category=None, rng=random):
    """Возвращает (категория, причина, состав аудитории). last_category — категория предыдущего ролика.
    Причины: nobody, kids, kids_tie, women/men (по полу), mixed, unknown, random_general."""
    w = {"kids": 0.0, "women": 0.0, "men": 0.0, "unknown": 0.0}
    for v in viewers:
        w[v.category] += v.weight
    comp = {k: round(x, 2) for k, x in w.items()}
    total = sum(w.values())
    if total == 0:
        return "general", "nobody", comp

    # 1) Дети: больше половины -> kids, ровно половина -> 50/50
    kid_share = w["kids"] / total
    if kid_share > 0.5 + 1e-6:
        return _maybe_general("kids", "kids", comp, viewers, last_category, rng)
    if abs(kid_share - 0.5) <= 1e-6 and rng.random() < C.KIDS_TIE_CHANCE:
        return _maybe_general("kids", "kids_tie", comp, viewers, last_category, rng)

    # 2) Пол среди взрослых с определённым полом
    adults = w["women"] + w["men"]
    if adults == 0:
        return "general", "unknown", comp
    leader = "women" if w["women"] > w["men"] else "men"
    share = max(w["women"], w["men"]) / adults
    if share <= C.GENDER_GENERAL_MAX:
        return "general", "mixed", comp
    if share < C.GENDER_TARGET_MIN:
        p = (share - C.GENDER_GENERAL_MAX) / (C.GENDER_TARGET_MIN - C.GENDER_GENERAL_MAX)
        if rng.random() >= p:
            return "general", "mixed", comp
    return _maybe_general(leader, leader, comp, viewers, last_category, rng)


def _maybe_general(category, reason, comp, viewers, last_category, rng):
    """С шансом GENERAL_CHANCE заменяем целевой выбор на general,
    но не два general подряд, пока перед экраном есть люди (GENERAL_NO_REPEAT)."""
    if getattr(C, "GENERAL_NO_REPEAT", True) and last_category == "general":
        return category, reason, comp
    if rng.random() < C.GENERAL_CHANCE:
        return "general", "random_general", comp
    return category, reason, comp


REASON_TEXT = {
    "nobody": "no one in front of the screen",
    "kids": "children are the majority",
    "kids_tie": "half of the audience are children",
    "women": "women are the majority",
    "men": "men are the majority",
    "mixed": "mixed audience",
    "unknown": "audience not recognized",
    "random_general": "random general slot",
    "manual": "selected manually",
    "start": "system start",
}
