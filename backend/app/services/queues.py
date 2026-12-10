from dataclasses import dataclass
from datetime import date, datetime
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select, update
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.ai.features import observe_check_in
from app.models.booking import BookingSlot, TokenBooking, TokenStatus
from app.models.engagement import Notification
from app.services.notifications import notify
from app.models.identity import AuditLog, Shop
from app.models.queue import RUNNING, QueueRecord, QueueStatus
from app.schemas.queue import CustomerQueue, FinishService, OperatorQueue, OperatorToken, QueueOverview, QueueToken
from app.services import bookings


@dataclass
class QueueSnapshot:
    overview: QueueOverview
    serving: OperatorToken | None
    waiting: list[OperatorToken]
    by_booking: dict[UUID, OperatorToken]
    positions: dict[UUID, int]

    def operator(self) -> OperatorQueue:
        return OperatorQueue(
            **self.overview.model_dump(), serving=self.serving,
            next=self.waiting[0] if self.waiting else None, waiting=self.waiting,
        )

    def customer(self, token_id: UUID) -> CustomerQueue:
        def public(entry: OperatorToken | None) -> QueueToken | None:
            return QueueToken.model_validate(entry.model_dump()) if entry else None

        return CustomerQueue(
            **self.overview.model_dump(), serving=public(self.serving),
            next=public(self.waiting[0]) if self.waiting else None,
            own_token=public(self.by_booking.get(token_id)), position=self.positions.get(token_id),
        )


def read_snapshot(db: Session, shop_id: UUID, day: date, now: datetime) -> QueueSnapshot:
    shop = bookings.shop_for_booking(db, shop_id)
    rows = db.execute(
        select(QueueRecord, TokenBooking, BookingSlot.ends_at)
        .join(TokenBooking, TokenBooking.id == QueueRecord.booking_id)
        .join(BookingSlot, BookingSlot.id == TokenBooking.slot_id)
        .where(QueueRecord.shop_id == shop_id, QueueRecord.service_date == day)
        .order_by(QueueRecord.checked_in_at, QueueRecord.id)
    )
    serving = None
    waiting = []
    by_booking = {}
    positions = {}
    completed = 0
    delayed = 0
    current_day = day == bookings.service_today(now)
    for record, booking, ends_at in rows:
        status = record.status
        if status in RUNNING and (not current_day or booking.status in (
            TokenStatus.CANCELLED, TokenStatus.EXPIRED, TokenStatus.NO_SHOW,
        )):
            status = QueueStatus.NO_SHOW
        entry = OperatorToken(
            id=record.id, token_number=bookings.number_label(shop, booking), status=status,
            delayed=status == QueueStatus.WAITING and bookings.utc(ends_at) <= now,
        )
        by_booking[record.booking_id] = entry
        if status == QueueStatus.WAITING:
            waiting.append(entry)
            positions[record.booking_id] = len(waiting)
            delayed += int(entry.delayed)
        elif status == QueueStatus.NOW_SERVING:
            serving = entry
        elif status == QueueStatus.COMPLETED:
            completed += 1
    overview = QueueOverview(
        shop_name=shop.name, date=day, waiting_count=len(waiting), completed_count=completed, delayed_count=delayed,
    )
    return QueueSnapshot(overview, serving, waiting, by_booking, positions)


def snapshot_from_engine(engine: Engine, shop_id: UUID, day: date) -> QueueSnapshot:
    with Session(engine) as db:
        return read_snapshot(db, shop_id, day, bookings.now_utc())


def enqueue(db: Session, booking: TokenBooking, now: datetime, actor_id: UUID) -> QueueRecord:
    entry = QueueRecord(
        booking_id=booking.id, shop_id=booking.shop_id, service_date=booking.service_date,
        status=QueueStatus.WAITING, checked_in_at=now,
    )
    db.add(entry)
    booking.status = TokenStatus.WAITING
    booking.confirmed_at = booking.confirmed_at or now
    observe_check_in(db, entry, now)
    notify(db, booking.customer_id, "booking_confirmed", booking.id)
    db.add(AuditLog(actor_id=actor_id, target_id=booking.id, action="token.confirmed"))
    return entry


def call_next(db: Session, shop_id: UUID, actor_id: UUID) -> OperatorQueue:
    shop = bookings.shop_for_booking(db, shop_id, lock=True)
    now = bookings.now_utc()
    day = bookings.service_today(now)
    scope = (QueueRecord.shop_id == shop.id, QueueRecord.service_date == day)
    if db.scalar(select(QueueRecord.id).where(*scope, QueueRecord.status == QueueStatus.NOW_SERVING)) is not None:
        raise HTTPException(409, "Finish the current queue service before calling the next token")
    entry = db.execute(select(QueueRecord, TokenBooking).join(TokenBooking).where(
        *scope, QueueRecord.status == QueueStatus.WAITING, TokenBooking.status == TokenStatus.WAITING,
    ).order_by(QueueRecord.checked_in_at, QueueRecord.id).limit(1)).one_or_none()
    if entry is None:
        raise HTTPException(409, "Nobody is waiting in this queue")
    record, booking = entry
    record.status = QueueStatus.NOW_SERVING
    record.called_at = now
    booking.status = TokenStatus.NOW_SERVING
    notify(db, booking.customer_id, "queue_called", booking.id)
    following = db.scalar(select(TokenBooking).join(QueueRecord).where(
        *scope, QueueRecord.status == QueueStatus.WAITING, TokenBooking.status == TokenStatus.WAITING,
        ~select(Notification.id).where(Notification.kind == "queue_approaching",
            Notification.event_id == TokenBooking.id).exists(),
    ).order_by(QueueRecord.checked_in_at, QueueRecord.id).limit(1))
    if following is not None:
        notify(db, following.customer_id, "queue_approaching", following.id)
    db.add(AuditLog(actor_id=actor_id, target_id=booking.id, action="queue.called"))
    result = read_snapshot(db, shop.id, day, now).operator()
    db.commit()
    return result


def finish_service(
    db: Session, shop_id: UUID, entry_id: UUID, data: FinishService, actor_id: UUID,
) -> OperatorQueue:
    shop = bookings.shop_for_booking(db, shop_id, lock=True)
    now = bookings.now_utc()
    day = bookings.service_today(now)
    entry = db.execute(select(QueueRecord, TokenBooking, BookingSlot)
        .join(TokenBooking, TokenBooking.id == QueueRecord.booking_id)
        .join(BookingSlot, BookingSlot.id == TokenBooking.slot_id).where(
        QueueRecord.shop_id == shop.id, QueueRecord.service_date == day, QueueRecord.id == entry_id,
    )).one_or_none()
    if entry is None:
        raise HTTPException(404, "Queue entry not found")
    record, booking, slot = entry
    disposition = QueueStatus(data.disposition)
    if record.status != disposition:
        if record.status != QueueStatus.NOW_SERVING:
            raise HTTPException(409, "This token is not being served")
        record.status = disposition
        record.finished_at = now
        if disposition == QueueStatus.NO_SHOW:
            booking.status = TokenStatus.NO_SHOW
        elif booking.status == TokenStatus.NOW_SERVING:
            booking.status = TokenStatus.EXPIRED if bookings.utc(slot.ends_at) <= now else TokenStatus.CONFIRMED
        action = "queue.no_show" if disposition == QueueStatus.NO_SHOW else "queue.service_finished"
        db.add(AuditLog(actor_id=actor_id, target_id=booking.id, action=action))
    result = read_snapshot(db, shop.id, day, now).operator()
    db.commit()
    return result


def close_previous_days(db: Session, now: datetime) -> None:
    day = bookings.service_today(now)
    db.execute(update(QueueRecord).where(
        QueueRecord.service_date < day, QueueRecord.status.in_(RUNNING),
    ).values(status=QueueStatus.NO_SHOW, finished_at=now))
