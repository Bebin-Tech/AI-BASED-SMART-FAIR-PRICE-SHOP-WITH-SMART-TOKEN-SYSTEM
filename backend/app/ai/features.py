from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from statistics import mean, median
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.prediction import WaitObservation
from app.models.queue import QueueRecord, QueueStatus
from app.services import bookings

DEFAULT_SERVICE_MINUTES = 4.0
ACTIVE_COUNTERS = 1
MAX_WAIT_MINUTES = 24 * 60


@dataclass(frozen=True)
class WaitFeatures:
    queue_length: int
    customers_ahead: int
    historical_service_minutes: float
    recent_service_minutes: float
    serving_elapsed_minutes: float
    busy_counters: int
    hour: float
    weekday: int
    historical_hour_wait_minutes: float
    active_counters: int


def duration_minutes(start: datetime, end: datetime) -> float:
    return (bookings.utc(end) - bookings.utc(start)).total_seconds() / 60


def observed_service(db: Session, shop_id: UUID, now: datetime) -> tuple[float, float]:
    rows = db.execute(select(QueueRecord.called_at, QueueRecord.finished_at).where(
        QueueRecord.shop_id == shop_id, QueueRecord.status == QueueStatus.COMPLETED,
        QueueRecord.called_at.is_not(None), QueueRecord.finished_at <= now,
        QueueRecord.finished_at >= now - timedelta(days=28),
    ).order_by(QueueRecord.finished_at.desc()).limit(80))
    times = [duration_minutes(start, end) for start, end in rows]
    valid = [minutes for minutes in times if 0.1 <= minutes <= 180]
    historical = mean(valid) if valid else DEFAULT_SERVICE_MINUTES
    recent = mean(valid[:5]) if valid else historical
    return historical, recent


def hourly_wait(db: Session, shop_id: UUID, hour: int, now: datetime) -> float:
    rows = db.execute(select(WaitObservation.observed_at, QueueRecord.called_at)
                      .join(QueueRecord, QueueRecord.id == WaitObservation.queue_id)
                      .where(WaitObservation.shop_id == shop_id, WaitObservation.hour == hour,
                             QueueRecord.called_at <= now, WaitObservation.observed_at < now,
                             WaitObservation.observed_at >= now - timedelta(days=56))
                      .order_by(WaitObservation.observed_at.desc()).limit(80))
    observed = [duration_minutes(start, end) for start, end in rows]
    usable = [value for value in observed if 0 <= value <= MAX_WAIT_MINUTES]
    return median(usable) if usable else 0.0


def collect_features(
    db: Session, shop_id: UUID, now: datetime, *, waiting: int, ahead: int,
) -> WaitFeatures:
    local = now.astimezone(bookings.SHOP_TIME)
    historical, recent = observed_service(db, shop_id, now)
    serving = db.scalar(select(QueueRecord.called_at).where(
        QueueRecord.shop_id == shop_id, QueueRecord.service_date == local.date(),
        QueueRecord.status == QueueStatus.NOW_SERVING,
    ))
    elapsed = max(0.0, duration_minutes(serving, now)) if serving else 0.0
    return WaitFeatures(
        queue_length=waiting, customers_ahead=ahead,
        historical_service_minutes=historical, recent_service_minutes=recent,
        serving_elapsed_minutes=elapsed, busy_counters=int(serving is not None),
        hour=local.hour + local.minute / 60, weekday=local.weekday(),
        historical_hour_wait_minutes=hourly_wait(db, shop_id, local.hour, now),
        active_counters=ACTIVE_COUNTERS,
    )


def observe_check_in(db: Session, entry: QueueRecord, now: datetime) -> None:
    waiting = db.scalar(select(func.count()).select_from(QueueRecord).where(
        QueueRecord.shop_id == entry.shop_id, QueueRecord.service_date == entry.service_date,
        QueueRecord.status == QueueStatus.WAITING,
    ))
    features = collect_features(db, entry.shop_id, now, waiting=waiting, ahead=waiting - 1)
    db.add(WaitObservation(
        queue_id=entry.id, shop_id=entry.shop_id, hour=int(features.hour), observed_at=now, features=asdict(features),
    ))


def heuristic(features: WaitFeatures) -> float:
    pace = features.recent_service_minutes
    residual = max(0.5, pace - features.serving_elapsed_minutes) if features.busy_counters else 0.0
    return (features.customers_ahead * pace + residual) / features.active_counters


def congestion(features: WaitFeatures) -> str:
    per_counter = features.queue_length / features.active_counters
    if per_counter >= 8:
        return "HIGH"
    if per_counter >= 4:
        return "MODERATE"
    return "LOW"
