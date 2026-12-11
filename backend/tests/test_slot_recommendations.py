from datetime import UTC, datetime, timedelta
from unittest.mock import Mock
from uuid import uuid4

from app.schemas.booking import SlotDay, SlotView
from app.services.slot_recommendations import evaluate, recommend_slots


def test_recommendation_compares_available_slots_with_enough_observations():
    now = datetime(2026, 12, 11, 2, tzinfo=UTC)
    starts = [now + timedelta(hours=hour) for hour in (1, 2, 3)]
    slots = [
        SlotView(id=uuid4(), starts_at=start, ends_at=start + timedelta(hours=1), capacity=5, available=available)
        for start, available in zip(starts, (2, 0, 3))
    ]
    db = Mock()
    rows = []
    for start, wait in zip(starts, (12, 1, 4)):
        for days_ago in range(1, 6):
            historical = start - timedelta(days=days_ago)
            rows.append((historical, historical, historical + timedelta(minutes=wait)))
    db.execute.return_value = rows

    day = SlotDay(date=now.date(), shop_name="Test shop", daily_limit=15, items=slots)
    result = recommend_slots(db, uuid4(), day, now)
    assert [(slot.estimated_wait_minutes, slot.recommended) for slot in result.items] == [
        (12, False), (None, False), (4, True),
    ]


def test_weekday_model_beats_baseline_on_later_days_with_weekday_effect():
    start = datetime(2026, 1, 1, 10, tzinfo=UTC)
    slots = [start + timedelta(days=day) for day in range(70)]
    samples = [(slot, 4 if slot.weekday() < 5 else 20) for slot in slots]
    report = evaluate(samples)
    assert report == {"validation_rows": 14, "weekday_mae": 0, "hourly_mae": 32 / 7, "use_weekday": True}
    assert not evaluate(samples[:5])["use_weekday"]
