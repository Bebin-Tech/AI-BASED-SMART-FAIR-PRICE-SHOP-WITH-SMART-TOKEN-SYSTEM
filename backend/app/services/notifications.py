import asyncio
import logging
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import Engine, exists, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.models.booking import BookingSlot, TokenBooking, TokenStatus
from app.models.engagement import Notification
from app.models.identity import Shop

logger = logging.getLogger(__name__)


def notify(db: Session, user_id: UUID, kind: str, target_id: UUID, *, event_id: UUID | None = None) -> None:
    db.add(Notification(user_id=user_id, kind=kind, target_id=target_id, event_id=event_id or target_id))


def send_reminders(engine: Engine, now: datetime) -> int:
    with Session(engine) as db, db.begin():
        sent = exists().where(
            Notification.user_id == TokenBooking.customer_id,
            Notification.kind == "booking_reminder",
            Notification.event_id == TokenBooking.id,
        )
        bookings = db.scalars(select(TokenBooking).join(BookingSlot, BookingSlot.id == TokenBooking.slot_id)
            .join(Shop, Shop.id == TokenBooking.shop_id).where(
                Shop.is_active.is_(True), TokenBooking.status == TokenStatus.BOOKED,
                BookingSlot.starts_at > now, BookingSlot.starts_at <= now + timedelta(hours=1), ~sent,
            ).order_by(BookingSlot.starts_at, TokenBooking.id).limit(200)
            .with_for_update(of=TokenBooking, skip_locked=True)).all()
        # PostgreSQL gives each statement a fresh snapshot at READ COMMITTED. Recheck after locking.
        count = 0
        for booking in bookings:
            if db.scalar(select(Notification.id).where(
                Notification.user_id == booking.customer_id,
                Notification.kind == "booking_reminder", Notification.event_id == booking.id,
            )) is None:
                notify(db, booking.customer_id, "booking_reminder", booking.id)
                count += 1
        return count


async def reminder_loop(engine: Engine, stop: asyncio.Event) -> None:
    while not stop.is_set():
        try:
            await asyncio.to_thread(send_reminders, engine, datetime.now(UTC))
        except SQLAlchemyError:
            logger.exception("Booking reminder sweep failed")
        try:
            await asyncio.wait_for(stop.wait(), timeout=60)
        except TimeoutError:
            continue
