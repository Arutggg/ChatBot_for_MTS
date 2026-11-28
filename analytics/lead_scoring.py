"""Lead scoring v1 (правило из docs/06_lead_card_spec.md, §6.3).

Запуск самопроверки: python analytics/lead_scoring.py
"""
from __future__ import annotations

SEGMENT_POINTS = {"S4": 30, "S2": 20, "S1": 10, "S3": 10, "S5": 0}
FACT_KEYS = ("object_type", "scale", "region", "current_state", "urgency", "decision_maker")


def scale_points(segment: str, scale_n: int | None) -> int:
    if not scale_n:
        return 0
    big = {"S1": 10, "S2": 100, "S3": 100, "S4": 100}.get(segment, 10)
    if scale_n >= big:
        return 20
    if segment == "S1" and scale_n >= 2:
        return 10
    return 0


def score_lead(lead: dict) -> tuple[int, str]:
    seg = lead.get("segment") or ""
    facts = lead.get("facts") or {}
    s = SEGMENT_POINTS.get(seg, 0)
    s += scale_points(seg, lead.get("scale_n"))
    if lead.get("task_summary"):
        s += 15
    if sum(1 for k in FACT_KEYS if facts.get(k)) >= 3:
        s += 10
    if lead.get("urgent"):
        s += 10
    if lead.get("asked_price"):
        s += 5
    if lead.get("user_requested_contact"):
        s += 10
    s = min(s, 100)
    temp = "hot" if s >= 70 else "warm" if s >= 40 else "cold"
    return s, temp


def _selftest() -> None:
    cafe = {"segment": "S1", "scale_n": 2, "task_summary": "Два кафе, счета выросли",
            "facts": {"object_type": "кафе", "scale": "2", "current_state": "категория неизвестна", "decision_maker": "собственник"},
            "asked_price": True, "user_requested_contact": False}
    rso = {"segment": "S4", "scale_n": 5000, "task_summary": "Хищения", "facts": {"scale": "5000"}, "urgent": True}
    empty = {"segment": "S1"}
    assert score_lead(cafe) == (50, "warm"), score_lead(cafe)
    assert score_lead(rso) == (75, "hot"), score_lead(rso)
    assert score_lead(empty) == (10, "cold"), score_lead(empty)
    print("lead_scoring: self-test OK")


if __name__ == "__main__":
    _selftest()
