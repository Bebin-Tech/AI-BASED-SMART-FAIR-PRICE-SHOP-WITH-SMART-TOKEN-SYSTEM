from collections import defaultdict
from datetime import datetime, timedelta
from statistics import mean, median
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.booking import BookingSlot, TokenBooking
from app.models.queue import QueueRecord
from app.schemas.booking import SlotDay
from app.services.bookings import SHOP_TIME, service_today, utc


def fit(samples):
    hourly = defaultdict(list)
    weekly = defaultdict(list)
    for slot, wait in samples:
        hourly[slot.hour].append(wait)
        weekly[slot.weekday(), slot.hour].append(wait)
    return tuple({key: median(values) for key, values in groups.items() if len(values) >= 5}
                 for groups in (hourly, weekly))


def evaluate(samples):
    """Compare both models on later service days with shared prediction coverage."""
    days = sorted({slot.date() for slot, _ in samples})
    if len(days) < 10:
        return {"validation_rows": 0, "weekday_mae": None, "hourly_mae": None, "use_weekday": False}
    cutoff = days[-max(2, len(days) // 5)]
    hourly, weekly = fit([(slot, wait) for slot, wait in samples if slot.date() < cutoff])
    errors = [(abs(weekly[key] - wait), abs(hourly[slot.hour] - wait))
              for slot, wait in samples if slot.date() >= cutoff
              and (key := (slot.weekday(), slot.hour)) in weekly and slot.hour in hourly]
    weekday_mae = mean(error[0] for error in errors) if errors else None
    hourly_mae = mean(error[1] for error in errors) if errors else None
    return {"validation_rows": len(errors), "weekday_mae": weekday_mae, "hourly_mae": hourly_mae,
            "use_weekday": len(errors) >= 10 and weekday_mae < hourly_mae}


def recorded_samples(db: Session, shop_id: UUID, now: datetime):
    observations = db.execute(
        select(BookingSlot.starts_at, QueueRecord.checked_in_at, QueueRecord.called_at)
        .join(TokenBooking, TokenBooking.slot_id == BookingSlot.id)
        .join(QueueRecord, QueueRecord.booking_id == TokenBooking.id)
        .where(QueueRecord.shop_id == shop_id,
               QueueRecord.service_date >= service_today(now) - timedelta(days=90),
               QueueRecord.called_at >= QueueRecord.checked_in_at,
               QueueRecord.called_at < now)
        .order_by(QueueRecord.service_date.desc(), QueueRecord.checked_in_at.desc(), QueueRecord.id)
        .limit(2000)
    )
    return [(utc(starts_at).astimezone(SHOP_TIME), (utc(called_at) - utc(checked_in_at)).total_seconds() / 60)
            for starts_at, checked_in_at, called_at in observations]


def recommend_slots(db: Session, shop_id: UUID, day: SlotDay, now: datetime) -> SlotDay:
    available = [slot for slot in day.items if slot.available > 0]
    if not available:
        return day
    samples = recorded_samples(db, shop_id, now)
    hourly, weekly = fit(samples)
    if not evaluate(samples)["use_weekday"]:
        weekly = {}

    estimated = []
    for slot in available:
        local = utc(slot.starts_at).astimezone(SHOP_TIME)
        wait = weekly.get((local.weekday(), local.hour), hourly.get(local.hour))
        if wait is not None:
            slot.estimated_wait_minutes = round(wait)
            estimated.append(slot)
    if len(estimated) > 1:
        min(estimated, key=lambda slot: (slot.estimated_wait_minutes, -slot.available, slot.starts_at)).recommended = True
    return day
