from datetime import UTC, date, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.api.customer import Customer, Offset, PageSize
from app.api.dependencies import DB, Principal, require_roles, require_shop_access
from app.models.booking import EXPIRABLE, BookingSlot, TokenBooking, TokenStatus
from app.models.customer import RationCard
from app.services.notifications import notify
from app.models.identity import AuditLog, Role, Shop
from app.models.queue import QueueRecord, QueueStatus
from app.schemas.booking import (
    BookingInput, BookingPage, BookingView, DailyLimit, QRInput, SlotDay, SlotInput, SlotView, VerifiedToken,
)
from app.services import bookings, queues
from app.services.slot_recommendations import recommend_slots
from app.services.households import eligible_card
from app.services.token_qr import qr_key, qr_png, token_id_from_qr

router = APIRouter(prefix="/api/v1", tags=["token booking"])
ShopOperator = Annotated[Principal, Depends(require_shop_access)]
ShopAdmin = Annotated[Principal, Depends(require_roles(Role.GOVERNMENT_ADMIN, Role.SHOP_ADMIN))]
QRKey = Annotated[str, Depends(qr_key)]
DayFilter = Annotated[date | None, Query(alias="date")]


def booking_select():
    return (select(TokenBooking, BookingSlot, Shop)
            .join(BookingSlot, TokenBooking.slot_id == BookingSlot.id)
            .join(Shop, TokenBooking.shop_id == Shop.id))


def own_booking(db: DB, customer: Customer, token_id: UUID, *, lock: bool = False):
    query = booking_select().where(TokenBooking.id == token_id, TokenBooking.customer_id == customer.user.id)
    if lock:
        query = query.with_for_update(of=TokenBooking).execution_options(populate_existing=True)
    row = db.execute(query).one_or_none()
    if row is None:
        raise HTTPException(404, "Token not found")
    return row


def read_slot(db: DB, slot_id: UUID) -> BookingSlot:
    slot = db.get(BookingSlot, slot_id)
    if slot is None:
        raise HTTPException(404, "Slot not found")
    return slot


def slot_day(db: DB, shop: Shop, day: date, now: datetime) -> SlotDay:
    bookings.validate_date(day, now)
    counts = bookings.capacity_counts(db, shop.id, day, now)
    slots = db.scalars(select(BookingSlot).where(
        BookingSlot.shop_id == shop.id, BookingSlot.service_date == day,
    ).order_by(BookingSlot.starts_at))
    return SlotDay(date=day, shop_name=shop.name, daily_limit=shop.daily_token_limit, items=[
        bookings.slot_view(slot, counts, shop.daily_token_limit, now) for slot in slots
    ])


@router.get("/customer/shops/{shop_id}/slots")
def customer_slots(shop_id: UUID, customer: Customer, db: DB, day: DayFilter = None) -> SlotDay:
    now = bookings.now_utc()
    shop = bookings.shop_for_booking(db, shop_id)
    return recommend_slots(db, shop.id, slot_day(db, shop, day or bookings.service_today(now), now), now)


@router.get("/shops/{shop_id}/booking-slots")
def operator_slots(shop_id: UUID, operator: ShopOperator, db: DB, day: DayFilter = None) -> SlotDay:
    now = bookings.now_utc()
    shop = bookings.shop_for_booking(db, shop_id)
    return slot_day(db, shop, day or bookings.service_today(now), now)


@router.put("/shops/{shop_id}/booking-limit")
def set_daily_limit(shop_id: UUID, data: DailyLimit, admin: ShopAdmin, operator: ShopOperator, db: DB) -> DailyLimit:
    shop = bookings.shop_for_booking(db, shop_id, lock=True)
    now = bookings.now_utc()
    today = bookings.service_today(now)
    exceeded = db.scalar(select(TokenBooking.service_date).join(BookingSlot, BookingSlot.id == TokenBooking.slot_id).where(
        TokenBooking.shop_id == shop_id, TokenBooking.service_date >= today,
        TokenBooking.status.not_in(bookings.FREE_CAPACITY),
        ~((TokenBooking.status.in_(EXPIRABLE)) & (BookingSlot.ends_at <= now)),
    ).group_by(TokenBooking.service_date).having(func.count() > data.daily_limit).limit(1))
    if exceeded is not None:
        raise HTTPException(409, "The new limit is below existing allocations")
    shop.daily_token_limit = data.daily_limit
    db.add(AuditLog(actor_id=admin.user.id, target_id=shop_id, action="booking.limit_updated"))
    db.commit()
    return data


@router.post("/shops/{shop_id}/booking-slots", status_code=201)
def create_slot(shop_id: UUID, data: SlotInput, admin: ShopAdmin, operator: ShopOperator, db: DB) -> SlotView:
    shop = bookings.shop_for_booking(db, shop_id, lock=True)
    now = bookings.now_utc()
    bookings.validate_date(data.date, now)
    start = datetime.combine(data.date, data.start, bookings.SHOP_TIME).astimezone(UTC)
    end = datetime.combine(data.date, data.end, bookings.SHOP_TIME).astimezone(UTC)
    if start <= now:
        raise HTTPException(422, "Slot start must be in the future")
    if db.scalar(select(BookingSlot.id).where(
        BookingSlot.shop_id == shop.id, BookingSlot.service_date == data.date,
        BookingSlot.starts_at < end, BookingSlot.ends_at > start,
    ).limit(1)) is not None:
        raise HTTPException(409, "This slot overlaps another slot")
    slot = BookingSlot(shop_id=shop.id, service_date=data.date, starts_at=start, ends_at=end, capacity=data.capacity)
    db.add(slot)
    db.flush()
    db.add(AuditLog(actor_id=admin.user.id, target_id=slot.id, action="booking.slot_created"))
    result = bookings.slot_view(slot, bookings.capacity_counts(db, shop.id, data.date, now), shop.daily_token_limit, now)
    db.commit()
    return result


@router.get("/customer/bookings")
def customer_bookings(
    customer: Customer, db: DB, response: Response, limit: PageSize = 20, offset: Offset = 0,
) -> BookingPage:
    now = bookings.now_utc()
    user_id = customer.user.id
    bookings.expire_tokens(db, now, user_id)
    rows = db.execute(booking_select().where(TokenBooking.customer_id == user_id).order_by(
        TokenBooking.created_at.desc(), TokenBooking.id.desc(),
    ).offset(offset).limit(limit + 1)).all()
    result = BookingPage(items=[bookings.booking_view(*row, now) for row in rows[:limit]], has_more=len(rows) > limit)
    db.commit()
    response.headers["Cache-Control"] = "no-store"
    return result


@router.get("/customer/bookings/{token_id}")
def booking_detail(token_id: UUID, customer: Customer, db: DB, response: Response) -> BookingView:
    response.headers["Cache-Control"] = "no-store"
    return bookings.booking_view(*own_booking(db, customer, token_id), bookings.now_utc())


def finish_booking(db: DB, booking: TokenBooking, slot: BookingSlot, shop: Shop, now: datetime) -> BookingView:
    result = bookings.booking_view(booking, slot, shop, now)
    db.commit()
    return result


@router.post("/customer/bookings", status_code=201)
def book(data: BookingInput, customer: Customer, db: DB) -> BookingView:
    user_id = customer.user.id
    bookings.lock_customer(db, user_id)
    store_slot = read_slot(db, data.slot_id)
    shop = bookings.shop_for_booking(db, store_slot.shop_id, lock=True)
    now = bookings.now_utc()
    bookings.expire_tokens(db, now, user_id)
    card_id = data.household_card_id or db.scalar(select(RationCard.id).where(RationCard.user_id == user_id))
    if card_id is None:
        raise HTTPException(409, "Register a ration card before booking")
    eligible_card(db, card_id, user_id, lock=True)
    bookings.expire_tokens(db, now, card_id=card_id)
    try:
        booking = bookings.write_booking(db, user_id, card_id, store_slot, shop, now)
        return finish_booking(db, booking, store_slot, shop, now)
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "This booking conflicts with an existing booking") from None


@router.post("/customer/bookings/{token_id}/cancel")
def cancel(token_id: UUID, customer: Customer, db: DB) -> BookingView:
    user_id = customer.user.id
    bookings.lock_customer(db, user_id)
    _, _, shop = own_booking(db, customer, token_id)
    db.execute(select(Shop.id).where(Shop.id == shop.id).with_for_update()).scalar_one()
    booking, slot, shop = own_booking(db, customer, token_id, lock=True)
    now = bookings.now_utc()
    if booking.status != TokenStatus.CANCELLED:
        if not bookings.booking_view(booking, slot, shop, now).can_manage:
            raise HTTPException(409, "This booking can no longer be cancelled")
        booking.status = TokenStatus.CANCELLED
        booking.cancelled_at = now
        notify(db, user_id, "booking_cancelled", booking.id)
        db.add(AuditLog(actor_id=user_id, target_id=booking.id, action="token.cancelled"))
    return finish_booking(db, booking, slot, shop, now)


@router.post("/customer/bookings/{token_id}/reschedule")
def reschedule(token_id: UUID, data: BookingInput, customer: Customer, db: DB) -> BookingView:
    user_id = customer.user.id
    bookings.lock_customer(db, user_id)
    previous, _, old_shop = own_booking(db, customer, token_id)
    shop = bookings.shop_for_booking(db, old_shop.id, lock=True)
    eligible_card(db, previous.ration_card_id, user_id, lock=True)
    old, old_slot, _ = own_booking(db, customer, token_id, lock=True)
    if data.household_card_id is not None and data.household_card_id != old.ration_card_id:
        raise HTTPException(422, "Reschedule must use the original household")
    now = bookings.now_utc()
    replacement = db.execute(booking_select().where(TokenBooking.replaces_id == old.id)).one_or_none()
    if replacement is not None and replacement[0].slot_id == data.slot_id:
        return bookings.booking_view(*replacement, now)
    if not bookings.booking_view(old, old_slot, shop, now).can_manage:
        raise HTTPException(409, "This booking can no longer be rescheduled")
    if old.slot_id == data.slot_id:
        return bookings.booking_view(old, old_slot, shop, now)
    new_slot = read_slot(db, data.slot_id)
    if new_slot.shop_id != shop.id:
        raise HTTPException(422, "Choose a replacement slot at the same shop")
    try:
        updated = bookings.write_booking(db, user_id, old.ration_card_id, new_slot, shop, now, replaced=old)
        return finish_booking(db, updated, new_slot, shop, now)
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "This replacement conflicts with an existing booking") from None


@router.get("/customer/bookings/{token_id}/qr", response_class=Response, responses={200: {"content": {"image/png": {}}}})
def download_qr(token_id: UUID, customer: Customer, db: DB, key: QRKey) -> Response:
    booking, slot, shop = own_booking(db, customer, token_id)
    eligible_card(db, booking.ration_card_id, customer.user.id)
    if not bookings.booking_view(booking, slot, shop, bookings.now_utc()).has_qr:
        raise HTTPException(409, "A QR code is unavailable for this booking")
    return Response(qr_png(key, booking, slot), media_type="image/png", headers={
        "Cache-Control": "no-store", "Content-Disposition": 'attachment; filename="ration-token.png"',
    })


@router.post("/shops/{shop_id}/tokens/verify")
def verify_qr(shop_id: UUID, data: QRInput, db: DB, operator: ShopOperator, key: QRKey) -> VerifiedToken:
    token_id = token_id_from_qr(key, data.code.get_secret_value())
    bookings.shop_for_booking(db, shop_id, lock=True)
    candidate = db.execute(select(TokenBooking.ration_card_id, TokenBooking.customer_id).where(
        TokenBooking.id == token_id, TokenBooking.shop_id == shop_id,
    )).one_or_none()
    if candidate is not None:
        eligible_card(db, candidate.ration_card_id, candidate.customer_id, lock=True)
    row = db.execute(booking_select().where(
        TokenBooking.id == token_id, TokenBooking.shop_id == shop_id, Shop.is_active.is_(True),
    ).with_for_update(of=TokenBooking)).one_or_none()
    if row is None:
        raise HTTPException(404, "Token not found at this shop")
    booking, slot, shop = row
    now = bookings.now_utc()
    if not bookings.utc(slot.starts_at) <= now < bookings.utc(slot.ends_at) or booking.status in (
        TokenStatus.CANCELLED, TokenStatus.EXPIRED, TokenStatus.NO_SHOW, TokenStatus.COMPLETED,
    ):
        raise HTTPException(409, "This token cannot be verified for collection")
    entry = db.scalar(select(QueueRecord).where(QueueRecord.booking_id == booking.id))
    if entry is None and booking.status in EXPIRABLE:
        queues.enqueue(db, booking, now, operator.user.id)
    elif entry is None or entry.status == QueueStatus.NO_SHOW:
        raise HTTPException(409, "This token cannot be verified for collection")
    result = VerifiedToken(id=booking.id, token_number=bookings.number_label(shop, booking),
                           status=booking.status, confirmed_at=bookings.utc(booking.confirmed_at))
    db.commit()
    return result
