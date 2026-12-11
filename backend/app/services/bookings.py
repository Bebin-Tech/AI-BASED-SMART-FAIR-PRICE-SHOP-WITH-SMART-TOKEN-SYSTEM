import asyncio
import logging
from datetime import UTC, date, datetime, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.models.booking import ACTIVE, EXPIRABLE, FREE_CAPACITY, BookingSlot, TokenBooking, TokenStatus
from app.services.notifications import notify
from app.models.identity import AuditLog, Shop, User
from app.schemas.booking import BookingView, SlotView

SHOP_TIME = ZoneInfo("Asia/Kolkata")
BOOKING_HORIZON_DAYS = 30
logger = logging.getLogger(__name__)


def now_utc() -> datetime:
    return datetime.now(UTC)


def utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def service_today(now: datetime) -> date:
    return now.astimezone(SHOP_TIME).date()


def validate_date(day: date, now: datetime) -> None:
    today = service_today(now)
    if not today <= day <= today + timedelta(days=BOOKING_HORIZON_DAYS):
        raise HTTPException(422, "Choose a collection date within the booking window")


def lock_customer(db: Session, customer_id: UUID) -> None:
    db.execute(select(User.id).where(User.id == customer_id).with_for_update()).scalar_one()


def shop_for_booking(db: Session, shop_id: UUID, *, lock: bool = False) -> Shop:
    query = select(Shop).where(Shop.id == shop_id, Shop.is_active.is_(True))
    if lock:
        query = query.with_for_update().execution_options(populate_existing=True)
    shop = db.scalar(query)
    if shop is None:
        raise HTTPException(404, "Shop not found")
    return shop


def expire_tokens(db: Session, now: datetime, customer_id: UUID | None = None, *, card_id: UUID | None = None) -> None:
    ended_slots = select(BookingSlot.id).where(BookingSlot.ends_at <= now)
    query = update(TokenBooking).where(expired_condition(now, TokenBooking.slot_id.in_(ended_slots)))
    if customer_id is not None:
        query = query.where(TokenBooking.customer_id == customer_id)
    if card_id is not None:
        query = query.where(TokenBooking.ration_card_id == card_id)
    db.execute(query.values(status=TokenStatus.EXPIRED), execution_options={"synchronize_session": False})


def expired_condition(now: datetime, slot_ended):
    return or_(
        and_(TokenBooking.status.in_(EXPIRABLE), slot_ended),
        and_(TokenBooking.status.in_((TokenStatus.WAITING, TokenStatus.NOW_SERVING)),
             TokenBooking.service_date < service_today(now)),
    )


async def expiry_loop(engine: Engine, stop: asyncio.Event) -> None:
    from app.services.queues import close_previous_days

    def sweep() -> None:
        with Session(engine) as db, db.begin():
            now = now_utc()
            close_previous_days(db, now)
            expire_tokens(db, now)

    while not stop.is_set():
        try:
            await asyncio.wait_for(stop.wait(), timeout=60)
        except TimeoutError:
            try:
                await asyncio.to_thread(sweep)
            except SQLAlchemyError:
                logger.warning("Could not update expired bookings")


def number_label(shop: Shop, booking: TokenBooking) -> str:
    return f"{shop.code}-{booking.service_date:%Y%m%d}-{booking.daily_number:03d}"


def booking_view(booking: TokenBooking, slot: BookingSlot, shop: Shop, now: datetime) -> BookingView:
    expired = (
        booking.status in EXPIRABLE and utc(slot.ends_at) <= now
        or booking.status in (TokenStatus.WAITING, TokenStatus.NOW_SERVING) and booking.service_date < service_today(now)
    )
    status = TokenStatus.EXPIRED if expired else booking.status
    return BookingView(
        id=booking.id, shop_id=shop.id, shop_name=shop.name, token_number=number_label(shop, booking),
        status=status, service_date=booking.service_date,
        starts_at=utc(slot.starts_at), ends_at=utc(slot.ends_at),
        can_manage=status == TokenStatus.BOOKED and now < utc(slot.starts_at),
        has_qr=shop.is_active and status in EXPIRABLE, replaces_id=booking.replaces_id,
    )


def capacity_counts(db: Session, shop_id: UUID, day: date, now: datetime) -> dict[UUID, int]:
    return dict(db.execute(
        select(TokenBooking.slot_id, func.count()).join(BookingSlot, BookingSlot.id == TokenBooking.slot_id)
        .where(
            TokenBooking.shop_id == shop_id, TokenBooking.service_date == day,
            TokenBooking.status.not_in(FREE_CAPACITY),
            ~((TokenBooking.status.in_(EXPIRABLE)) & (BookingSlot.ends_at <= now)),
        ).group_by(TokenBooking.slot_id)
    ).all())


def slot_view(slot: BookingSlot, counts: dict[UUID, int], daily_limit: int, now: datetime) -> SlotView:
    remaining = min(slot.capacity - counts.get(slot.id, 0), daily_limit - sum(counts.values()))
    return SlotView(
        id=slot.id, starts_at=utc(slot.starts_at), ends_at=utc(slot.ends_at), capacity=slot.capacity,
        available=max(0, remaining) if utc(slot.starts_at) > now else 0,
    )


def write_booking(
    db: Session, customer_id: UUID, card_id: UUID, slot: BookingSlot, shop: Shop, now: datetime,
    replaced: TokenBooking | None = None,
) -> TokenBooking:
    validate_date(slot.service_date, now)
    if utc(slot.starts_at) <= now:
        raise HTTPException(409, "This slot no longer accepts bookings")
    if replaced is None and db.scalar(select(TokenBooking.id).where(
        or_(TokenBooking.customer_id == customer_id, TokenBooking.ration_card_id == card_id),
        TokenBooking.status.in_(ACTIVE),
    )) is not None:
        raise HTTPException(409, "An active booking already exists")
    if replaced is not None:
        replaced.status = TokenStatus.CANCELLED
        replaced.cancelled_at = now
        db.flush()
    counts = capacity_counts(db, shop.id, slot.service_date, now)
    if slot_view(slot, counts, shop.daily_token_limit, now).available < 1:
        raise HTTPException(409, "This slot or shop day is full")
    last = db.scalar(select(func.max(TokenBooking.daily_number)).where(
        TokenBooking.shop_id == shop.id, TokenBooking.service_date == slot.service_date,
    ))
    booking = TokenBooking(
        customer_id=customer_id, ration_card_id=card_id, slot_id=slot.id, shop_id=shop.id,
        service_date=slot.service_date, daily_number=(last or 0) + 1, status=TokenStatus.BOOKED,
        replaces_id=replaced.id if replaced is not None else None,
    )
    db.add(booking)
    db.flush()
    action = "token.rescheduled" if replaced is not None else "token.booked"
    notify(db, customer_id, "booking_rescheduled" if replaced is not None else "booking_created", booking.id)
    db.add(AuditLog(actor_id=customer_id, target_id=booking.id, action=action))
    return booking
