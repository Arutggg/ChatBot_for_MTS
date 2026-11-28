"""Генерация СИНТЕТИЧЕСКИХ логов бота для проверки SQL-метрик и дашборда.

Данные выдуманные (кейс запрещает реальные ПДн и не даёт логов сайта).
Параметры воронки совпадают с допущениями analytics/business_case.py.

Запуск: python analytics/generate_synthetic_data.py   ->  data/sample/demo.db
"""
from __future__ import annotations

import json
import random
import sqlite3
import uuid
from datetime import datetime, timedelta
from pathlib import Path

sys_path = Path(__file__).resolve().parent
import sys
sys.path.insert(0, str(sys_path))
from lead_scoring import score_lead  # noqa: E402

ROOT = sys_path.parent
DB = ROOT / "data" / "sample" / "demo.db"
SCHEMA = sys_path / "sql" / "01_schema.sql"

SEGMENTS = {"S1": 0.50, "S2": 0.15, "S3": 0.15, "S4": 0.07, "S5": 0.13}
P = dict(engage=0.70, recommend=0.75, offer=0.70, accept=0.35, complete=0.85)
SEG_LIFT = {"S1": 1.0, "S2": 1.1, "S3": 0.9, "S4": 1.4, "S5": 0.0}  # S5 — без заявок


def uid() -> str:
    return str(uuid.UUID(int=random.getrandbits(128), version=4))


def main(n_sessions: int = 4000, seed: int = 42) -> None:
    random.seed(seed)
    DB.parent.mkdir(parents=True, exist_ok=True)
    if DB.exists():
        DB.unlink()
    con = sqlite3.connect(DB)
    con.executescript(SCHEMA.read_text(encoding="utf-8"))
    start = datetime(2026, 9, 7)

    ev, msgs, sess, leads = [], [], [], []

    def event(ts, visit, sid, name, **props):
        ev.append((uid(), ts.isoformat(), visit, sid, name, json.dumps(props, ensure_ascii=False)))

    for _ in range(n_sessions):
        visit, sid = uid(), uid()
        ts = start + timedelta(minutes=random.randint(0, 12 * 7 * 24 * 60))
        seg = random.choices(list(SEGMENTS), weights=SEGMENTS.values())[0]
        sess.append((sid, visit, ts.isoformat(), None, "/", random.choice(["yandex", "google", "direct", "email"]), seg, None))
        event(ts, visit, sid, "widget_open")
        if random.random() > P["engage"]:
            continue
        turn = 0

        def exchange(msg_type, intent, n_words):
            nonlocal ts, turn
            turn += 1
            ts += timedelta(seconds=random.randint(10, 60))
            msgs.append((uid(), sid, ts.isoformat(), "user", turn, None, intent, random.randint(3, 40), None, None, None, None, None, None))
            event(ts, visit, sid, "user_message", turn_n=turn)
            r_ms = random.randint(80, 400)
            l_ms = int(random.lognormvariate(7.9, 0.35))
            lat = r_ms + l_ms + random.randint(100, 400)
            ts += timedelta(milliseconds=lat)
            fb = random.choices([1, -1, None], weights=[0.18, 0.04, 0.78])[0]
            score = round(random.betavariate(5, 2) if msg_type == "answer" else random.betavariate(2, 4), 3)
            msgs.append((uid(), sid, ts.isoformat(), "bot", turn, msg_type, intent, n_words, lat, r_ms, l_ms, score,
                         json.dumps([f"kb_doc_{random.randint(1, 60):03d}" for _ in range(3)]), fb))
            event(ts, visit, sid, "bot_message", type=msg_type, latency_ms=lat, segment=seg)

        exchange("clarify", "problem_description", random.randint(25, 60))
        if random.random() < 0.10:
            exchange(random.choice(["no_answer", "out_of_scope"]), "tech_support", random.randint(30, 60))
        if random.random() > P["recommend"]:
            continue
        exchange("answer", "product_question", random.randint(60, 150))
        lift = SEG_LIFT[seg]
        if lift == 0 or random.random() > P["offer"]:
            continue
        event(ts, visit, sid, "lead_offer_shown", trigger="recommend")
        if random.random() > min(P["accept"] * lift, 0.95):
            event(ts, visit, sid, "lead_offer_declined")
            continue
        event(ts, visit, sid, "lead_offer_accepted")
        if random.random() > P["complete"]:
            continue
        ts += timedelta(seconds=random.randint(30, 120))
        n_facts = random.choices([1, 2, 3, 4, 5], weights=[0.08, 0.17, 0.35, 0.25, 0.15])[0]
        facts = {k: "x" for k in ["object_type", "scale", "region", "current_state", "urgency"][:n_facts]}
        scale_n = {"S1": random.choice([1, 1, 2, 3, 12]), "S2": random.choice([20, 60, 150]),
                   "S3": random.choice([40, 120, 300]), "S4": random.choice([500, 5000])}[seg]
        lead = {"segment": seg, "scale_n": scale_n, "task_summary": "…", "facts": facts,
                "urgent": random.random() < 0.25, "asked_price": random.random() < 0.5,
                "user_requested_contact": random.random() < 0.15}
        sc, temp = score_lead(lead)
        lid = uid()
        leads.append((lid, sid, ts.isoformat(), "Тестовый Клиент", "+79000000000", "ООО «Тест»", seg,
                      "синтетическая задача", n_facts, sc, temp, "{}"))
        event(ts, visit, sid, "lead_created", lead_id=lid, segment=seg, lead_score=sc)

    con.executemany("INSERT INTO sessions VALUES (?,?,?,?,?,?,?,?)", sess)
    con.executemany("INSERT INTO messages VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", msgs)
    con.executemany("INSERT INTO leads VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", leads)
    con.executemany("INSERT INTO events VALUES (?,?,?,?,?,?)", ev)
    con.commit()
    con.close()
    print(f"OK: {DB.relative_to(ROOT)} — сессий {len(sess)}, сообщений {len(msgs)}, заявок {len(leads)}, событий {len(ev)}")


if __name__ == "__main__":
    main()
