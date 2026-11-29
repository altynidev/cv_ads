# Хранение анонимных событий: никаких фото и лиц.
#   impressions — каждый показ ролика: что, кому, почему, какой была аудитория
#   visitors    — каждый посетитель: когда пришёл/ушёл, сколько стоял, пол, возрастная группа,
#                 получил ли рекламу своей категории
import sqlite3
import time
from datetime import datetime

from config import DB_FILE


def connect():
    conn = sqlite3.connect(DB_FILE, timeout=5, check_same_thread=False)
    conn.execute("""CREATE TABLE IF NOT EXISTS impressions (
        id INTEGER PRIMARY KEY, ts REAL, day TEXT, video TEXT, category TEXT, reason TEXT,
        women REAL, men REAL, kids REAL, unknown REAL)""")
    conn.execute("""CREATE TABLE IF NOT EXISTS visitors (
        id INTEGER PRIMARY KEY, first_seen REAL, last_seen REAL, day TEXT, dwell_sec REAL,
        category TEXT, gender TEXT, age_group TEXT, age REAL, got_own_ad INTEGER DEFAULT 0)""")
    conn.commit()
    return conn


def today():
    return datetime.now().strftime("%Y-%m-%d")


def log_impression(conn, video, category, reason, comp):
    conn.execute("INSERT INTO impressions (ts, day, video, category, reason, women, men, kids, unknown) "
                 "VALUES (?,?,?,?,?,?,?,?,?)",
                 (time.time(), today(), video, category, reason,
                  comp.get("women", 0), comp.get("men", 0), comp.get("kids", 0), comp.get("unknown", 0)))
    conn.commit()


def start_visitor(conn, first_seen, category, gender, age_group, age):
    cur = conn.execute("INSERT INTO visitors (first_seen, last_seen, day, dwell_sec, category, gender, "
                       "age_group, age) VALUES (?,?,?,?,?,?,?,?)",
                       (first_seen, first_seen, today(), 0, category, gender, age_group, age))
    conn.commit()
    return cur.lastrowid


def finish_visitor(conn, visitor_id, last_seen, dwell, category, gender, age_group, age, got_own_ad):
    conn.execute("UPDATE visitors SET last_seen=?, dwell_sec=?, category=?, gender=?, age_group=?, age=?, "
                 "got_own_ad=? WHERE id=?",
                 (last_seen, dwell, category, gender, age_group, age, int(got_own_ad), visitor_id))
    conn.commit()


def impressions_today(conn):
    """Сколько раз сегодня показан каждый ролик — для равномерной ротации."""
    rows = conn.execute("SELECT video, COUNT(*) FROM impressions WHERE day=? GROUP BY video", (today(),))
    return dict(rows.fetchall())
