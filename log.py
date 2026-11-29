# Понятный вывод в терминал: шапка при запуске и короткие цветные строки событий.
import os
import time

os.system("")   # включает цвета в терминале Windows

RESET, DIM, BOLD = "\033[0m", "\033[2m", "\033[1m"
COLORS = {"women": "\033[95m", "men": "\033[94m", "kids": "\033[93m", "general": "\033[37m",
          "unknown": "\033[90m", "ok": "\033[92m", "err": "\033[91m", "info": "\033[96m"}
CAT_RU = {"women": "женщина", "men": "мужчина", "kids": "ребёнок", "unknown": "пол не определён"}
GROUP_RU = {"women": "Женщины", "men": "Мужчины", "kids": "Дети", "general": "Общая"}
REASON_RU = {
    "nobody": "перед экраном никого",
    "kids": "детей больше половины",
    "kids_tie": "детей ровно половина, выпали дети",
    "women": "женщин большинство",
    "men": "мужчин большинство",
    "mixed": "смешанная аудитория",
    "unknown": "аудитория не распознана",
    "random_general": "случайный общий ролик",
    "manual": "выбрано вручную",
}


def _t():
    return f"{DIM}{time.strftime('%H:%M:%S')}{RESET}"


def banner(brand, port, source_info, library):
    line = "─" * 58
    counts = "  ·  ".join(f"{COLORS[c]}{GROUP_RU[c]} {len(v)}{RESET}" for c, v in library.items())
    empty = [GROUP_RU[c] for c, v in library.items() if not v]
    print(f"\n{line}\n  {COLORS['ok']}{BOLD}Система запущена{RESET}\n{line}")
    print(f"  Панель управления   {COLORS['info']}http://localhost:{port}/control{RESET}")
    print(f"  Рекламный экран     {COLORS['info']}http://localhost:{port}/screen{RESET}")
    print(f"  Аналитика           {COLORS['info']}http://localhost:{port}/analytics{RESET}")
    print(f"  Источник видео      {source_info}")
    print(f"  Ролики              {counts}")
    if empty:
        print(f"  {COLORS['err']}Нет роликов в категориях: {', '.join(empty)}{RESET}")
    print(f"  Остановить          Ctrl+C\n{line}")
    print(f"  {DIM}▶ ролик   + пришёл посетитель   − ушёл посетитель{RESET}\n")


def ad(title, category, reason, comp):
    c = COLORS.get(category, "")
    who = " ".join(f"{GROUP_RU[k][0]}{v:g}" for k, v in comp.items() if v and k in GROUP_RU)
    weights = f"  {DIM}[{who}]{RESET}" if who else ""
    print(f"{_t()}  {c}▶ {title[:16]:<16}{RESET} {c}{GROUP_RU.get(category, category):<7}{RESET} "
          f"{REASON_RU.get(reason, reason)}{weights}")


def visitor_in(vid, category, age_label):
    c = COLORS.get(category, "")
    print(f"{_t()}  {c}+ посетитель #{vid}{RESET}: {CAT_RU.get(category, category)}, {age_label}")


def visitor_out(vid, category, dwell, served):
    c = COLORS.get(category, "")
    got = "видел свою рекламу" if served else "своей рекламы не видел"
    print(f"{_t()}  {DIM}{c}− посетитель #{vid} ушёл{RESET}{DIM}: у экрана {dwell:.0f} с, {got}{RESET}")


def info(text):
    print(f"{_t()}  {COLORS['info']}{text}{RESET}")


def error(text):
    print(f"{_t()}  {COLORS['err']}{text}{RESET}")
