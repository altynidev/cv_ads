# Веб-сервер интерфейса. Запуск: python server.py  ->  http://localhost:8000
#   /control    — панель для стейкхолдеров: камера, текущая реклама, управление
#   /screen     — сам рекламный экран (открыть на ТВ/мониторе, F11 — полный экран)
#   /analytics  — графики и статистика
import os
os.environ.setdefault("OPENCV_LOG_LEVEL", "ERROR")   # без технических предупреждений OpenCV

import asyncio
import json
import sqlite3
import threading
import time
from contextlib import asynccontextmanager
from datetime import datetime

import uvicorn
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, RedirectResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles

import config as C
import db
import log
from engine import Engine

engine: Engine = None
STOP = threading.Event()   # Ctrl+C: открытые потоки (камера, события) сами завершаются


@asynccontextmanager
async def lifespan(app):
    global engine
    # Windows: браузер обрывает соединение при смене ролика -> безвредная ошибка ConnectionResetError.
    # Не засоряем ею консоль, все остальные ошибки показываем как обычно.
    loop = asyncio.get_running_loop()
    def quiet(loop, context):
        if isinstance(context.get("exception"), (ConnectionResetError, ConnectionAbortedError)):
            return
        loop.default_exception_handler(context)
    loop.set_exception_handler(quiet)
    print("Загрузка моделей...")
    engine = Engine()
    log.banner(C.BRAND_NAME, C.SERVER_PORT, engine.source_info, engine.library)
    engine.start()
    yield


app = FastAPI(lifespan=lifespan)


@app.middleware("http")
async def no_cache_static(request, call_next):
    """Браузер не должен хранить старые версии интерфейса: после правок кода
    страница сразу берёт новые common.js / style.css (без Ctrl+F5)."""
    response = await call_next(request)
    if request.url.path.startswith("/static") or request.url.path in ("/control", "/screen", "/analytics"):
        response.headers["Cache-Control"] = "no-cache"
    return response
os.makedirs(C.ADS_DIR, exist_ok=True)
app.mount("/ads", StaticFiles(directory=C.ADS_DIR), name="ads")
app.mount("/static", StaticFiles(directory="static"), name="static")


# ---------------------------------------------------------------- страницы

@app.get("/")
def index():
    return RedirectResponse("/control")


@app.get("/control")
def control():
    return FileResponse("static/control.html")


@app.get("/screen")
def screen():
    return FileResponse("static/screen.html")


@app.get("/analytics")
def analytics_page():
    return FileResponse("static/analytics.html")


# ---------------------------------------------------------------- живые данные

@app.get("/camera.mjpg")
async def camera(request: Request):
    """Видео с камеры (с рамками и размытыми лицами) как MJPEG-поток."""
    async def frames():
        last = -1
        while not STOP.is_set() and not await request.is_disconnected():
            with engine.lock:
                jpeg, jid = engine.jpeg, engine.jpeg_id
            if jpeg and jid != last:
                last = jid
                yield b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + jpeg + b"\r\n"
            await asyncio.sleep(0.02)
    return StreamingResponse(frames(), media_type="multipart/x-mixed-replace; boundary=frame")


@app.get("/camera.jpg")
async def camera_frame(after: int = 0):
    """Следующий кадр камеры (ждёт до 2 с) + рамки лиц в заголовке X-Faces.
    Браузер сам запрашивает кадр за кадром: если источник подвис, просто ждёт, обновлять страницу не нужно."""
    for _ in range(100):
        with engine.lock:
            jpeg, jid, faces = engine.jpeg, engine.jpeg_id, engine.faces_ui
        if jpeg and jid != after:
            return Response(jpeg, media_type="image/jpeg",
                            headers={"X-Frame-Id": str(jid), "X-Faces": json.dumps(faces),
                                     "Cache-Control": "no-store"})
        if STOP.is_set():
            break
        await asyncio.sleep(0.02)
    return Response(status_code=204)


@app.get("/api/events")
async def events(request: Request):
    """Состояние системы (текущий ролик, аудитория, звук) — поток событий для страниц."""
    async def stream():
        last, last_sent = None, 0
        while not STOP.is_set() and not await request.is_disconnected():
            st = engine.state()
            key = json.dumps({k: v for k, v in st.items() if k != "server_time"}, default=str)
            if key != last or time.time() - last_sent > 1:
                last, last_sent = key, time.time()
                yield f"data: {json.dumps(st, default=str)}\n\n"
            await asyncio.sleep(0.1)
    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.get("/api/config")
def ui_config():
    return {"brand": C.BRAND_NAME, "tagline": C.BRAND_TAGLINE, "labels": C.CATEGORY_LABELS,
            "categories": C.CATEGORIES}


@app.get("/api/ads")
def ads():
    return {"library": engine.library, "counts": engine.counts}


@app.get("/api/sources")
def sources():
    os.makedirs(C.SOURCES_DIR, exist_ok=True)
    files = sorted(f for f in os.listdir(C.SOURCES_DIR)
                   if f.lower().endswith((".mp4", ".avi", ".mov", ".mkv", ".webm")))
    return {"current": str(engine.source),
            "options": [{"value": "0", "label": "Webcam 0 (built-in)"}, {"value": "1", "label": "Webcam 1 (USB)"},
                        {"value": "2", "label": "Webcam 2"}] +
                       [{"value": os.path.join(C.SOURCES_DIR, f), "label": f"Video: {f}"} for f in files]}


# ---------------------------------------------------------------- команды

@app.post("/api/play")
async def play(request: Request):
    engine.play_manual((await request.json())["id"])
    return {"ok": True}


@app.post("/api/mute")
async def mute(request: Request):
    engine.set_muted((await request.json())["muted"])
    return {"ok": True, "muted": engine.muted}


@app.post("/api/source")
async def set_source(request: Request):
    src = str((await request.json())["source"]).strip()
    engine.set_source(int(src) if src.isdigit() else src)
    return {"ok": True}


@app.post("/api/screen/ended")
async def ended(request: Request):
    engine.screen_ended((await request.json())["uid"])
    return {"ok": True}


# ---------------------------------------------------------------- аналитика

@app.get("/api/analytics")
def analytics(period: str = "today"):
    conn = sqlite3.connect(C.DB_FILE, timeout=5)
    q = lambda sql, args=(): conn.execute(sql, args).fetchall()
    where = "WHERE day = ?" if period == "today" else "WHERE ?=?"
    arg = (db.today(),) if period == "today" else (1, 1)

    visitors = q(f"SELECT COUNT(*) FROM visitors {where}", arg)[0] + \
        q(f"SELECT AVG(dwell_sec), AVG(got_own_ad) FROM visitors {where} AND dwell_sec > 0", arg)[0]  # только ушедшие
    imps = q(f"SELECT COUNT(*), AVG(reason NOT IN ('nobody','random_general','mixed','unknown','manual','start')) "
             f"FROM impressions {where}", arg)[0]
    out = {
        "kpi": {"visitors": visitors[0] or 0,
                "avg_dwell": round(visitors[1] or 0, 1),
                "got_own_ad": round((visitors[2] or 0) * 100),
                "impressions": imps[0] or 0,
                "targeted": round((imps[1] or 0) * 100)},
        "visitors_by_category": dict(q(f"SELECT category, COUNT(*) FROM visitors {where} GROUP BY category", arg)),
        "visitors_by_age": dict(q(f"SELECT age_group, COUNT(*) FROM visitors {where} GROUP BY age_group", arg)),
        "dwell_by_category": {k: round(v, 1) for k, v in
                              q(f"SELECT category, AVG(dwell_sec) FROM visitors {where} AND dwell_sec > 0 "
                                f"GROUP BY category", arg)},
        "impressions_by_ad": [{"video": v, "category": c, "count": n} for v, c, n in
                              q(f"SELECT video, substr(video, 1, instr(video,'/')-1), COUNT(*) "
                                f"FROM impressions {where} GROUP BY video ORDER BY 3 DESC", arg)],
        "impressions_by_reason": dict(q(f"SELECT reason, COUNT(*) FROM impressions {where} GROUP BY reason", arg)),
        "impressions_by_category": dict(q(f"SELECT category, COUNT(*) FROM impressions {where} GROUP BY category",
                                          arg)),
    }
    out["timeline"] = timeline(q, period)
    conn.close()
    return out


def timeline(q, period):
    """Поток посетителей по группам: сегодня — по минутам с полуночи, всё время — по часам."""
    now = time.time()
    if period == "today":
        start = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0).timestamp()
        step, fmt = 60, "%H:%M"
    else:
        first = q("SELECT MIN(first_seen) FROM visitors")[0][0] or now
        start = first - first % 3600
        step, fmt = 3600, "%d.%m %H:00"
    n = int((now - start) // step) + 1
    series = {c: [0] * n for c in ["women", "men", "kids", "unknown"]}
    for b, cat, cnt in q("SELECT CAST((first_seen - ?) / ? AS INT), category, COUNT(*) FROM visitors "
                         "WHERE first_seen >= ? GROUP BY 1, 2", (start, step, start)):
        if 0 <= b < n and cat in series:
            series[cat][b] = cnt
    labels = [datetime.fromtimestamp(start + i * step).strftime(fmt) for i in range(n)]
    return {"labels": labels, "series": series, "step": step}


if __name__ == "__main__":
    class Server(uvicorn.Server):
        def handle_exit(self, sig, frame):          # Ctrl+C
            STOP.set()
            super().handle_exit(sig, frame)

    print("Остановка: Ctrl+C (или просто закрой это окно)")
    Server(uvicorn.Config(app, host="0.0.0.0", port=C.SERVER_PORT, log_level="warning",
                          timeout_graceful_shutdown=2)).run()
    print("Сервер остановлен.")
    os._exit(0)   # сразу закрыть фоновые потоки камеры и анализа
