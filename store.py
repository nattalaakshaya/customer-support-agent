"""Small local JSON store for dashboard data (learning curve, escalations).
Hindsight holds the *memories*; this file only holds counters for charts."""
import json, os, random, datetime as dt

DATA = os.path.join(os.path.dirname(__file__), "data")
LOG = os.path.join(DATA, "ticket_log.json")
ESC = os.path.join(DATA, "escalations.json")


def _load(path, default):
    try:
        return json.load(open(path, encoding="utf-8"))
    except Exception:
        return default


def _save(path, obj):
    os.makedirs(DATA, exist_ok=True)
    json.dump(obj, open(path, "w", encoding="utf-8"), indent=2, ensure_ascii=False)


def now():
    return dt.datetime.now().isoformat(timespec="seconds")


def ensure_baseline():
    """First run: create 40 simulated past tickets so the learning curve has a story.
    They are flagged simulated=True and labelled as such in the UI."""
    if os.path.exists(LOG):
        return
    random.seed(7)
    cats = ["login_crash", "payment_pending", "face_id", "background_kill", "low_memory", "ssl_connection"]
    rows = []
    for i in range(40):
        p = 0.30 + 0.55 * i / 39  # success rate climbs 30% -> 85%
        rows.append({"ts": f"2026-11-{1 + i * 28 // 40:02d}T10:{i % 60:02d}:00", "customer_id": "sim",
                     "category": random.choice(cats), "first_try": random.random() < p,
                     "mood": random.randint(1, 5), "memory_on": True, "simulated": True})
    _save(LOG, rows)


def ticket_log():
    return _load(LOG, [])


def add_ticket(customer_id, category, first_try, mood, memory_on):
    rows = ticket_log()
    rows.append({"ts": now(), "customer_id": customer_id, "category": category, "first_try": bool(first_try),
                 "mood": mood, "memory_on": memory_on, "simulated": False})
    _save(LOG, rows)


def escalations():
    return _load(ESC, [])


def add_escalation(customer_id, category, summary):
    rows = escalations()
    rows.append({"id": len(rows) + 1, "ts": now(), "customer_id": customer_id, "category": category,
                 "summary": summary, "status": "open", "human_solution": ""})
    _save(ESC, rows)


def resolve_escalation(esc_id, solution):
    rows = escalations()
    for r in rows:
        if r["id"] == esc_id:
            r["status"], r["human_solution"] = "resolved", solution
    _save(ESC, rows)
