from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Response
from sqlalchemy import case, func, or_, select

from app.api.booking import DayFilter, ShopOperator
from app.api.customer import Offset, PageSize, Search
from app.api.dependencies import DB, Principal, active_assignment, require_roles
from app.models.booking import BookingSlot, TokenBooking, TokenStatus
from app.models.customer import CustomerProfile, RationCard
from app.models.identity import District, Role, Shop, User
from app.schemas.operations import (
    AssignedShop, CustomerContact, ShopBooking, ShopBookingPage, ShopCustomer, ShopCustomerPage, ShopDashboard,
)
from app.services import bookings

router = APIRouter(prefix="/api/v1", tags=["shop operations"])
AssignedOperator = Annotated[Principal, Depends(require_roles(Role.SHOP_ADMIN, Role.SHOP_STAFF))]


def no_store(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"


def customer_activity(shop_id: UUID):
    return select(
        TokenBooking.customer_id,
        func.max(TokenBooking.service_date).label("last_booking_date"),
        func.count().label("booking_count"),
    ).where(TokenBooking.shop_id == shop_id).group_by(TokenBooking.customer_id).subquery()


def effective_status(now):
    return case(
        (bookings.expired_condition(now, BookingSlot.ends_at <= now), TokenStatus.EXPIRED.value),
        else_=TokenBooking.status,
    )


def masked_card(suffix: str | None) -> str | None:
    return f"•••• {suffix}" if suffix else None


@router.get("/operator/shops")
def assigned_shops(operator: AssignedOperator, db: DB, response: Response) -> list[AssignedShop]:
    no_store(response)
    return list(db.scalars(select(Shop).where(
        Shop.id.in_(active_assignment(operator.user.id)),
    ).order_by(Shop.name, Shop.id)))


@router.get("/shops/{shop_id}/dashboard")
def shop_dashboard(shop_id: UUID, operator: ShopOperator, db: DB, response: Response, day: DayFilter = None) -> ShopDashboard:
    now = bookings.now_utc()
    day = day or bookings.service_today(now)
    shop = bookings.shop_for_booking(db, shop_id)
    status = effective_status(now)
    counts = dict(db.execute(
        select(status, func.count()).select_from(TokenBooking).join(BookingSlot, BookingSlot.id == TokenBooking.slot_id)
        .where(TokenBooking.shop_id == shop_id, TokenBooking.service_date == day).group_by(status)
    ).all())
    activity = customer_activity(shop_id)
    customer_count = db.scalar(select(func.count()).select_from(activity).join(
        User, User.id == activity.c.customer_id,
    ).where(User.is_active.is_(True), User.role == Role.CUSTOMER))
    no_store(response)
    return ShopDashboard(
        shop=AssignedShop.model_validate(shop), date=day, customer_count=customer_count or 0,
        booking_count=sum(counts.values()), awaiting_arrival_count=counts.get(TokenStatus.BOOKED, 0),
        cancelled_count=counts.get(TokenStatus.CANCELLED, 0),
    )


@router.get("/shops/{shop_id}/customers", response_model_exclude_none=True)
def shop_customers(
    shop_id: UUID, operator: ShopOperator, db: DB, response: Response,
    q: Search = "", limit: PageSize = 20, offset: Offset = 0,
) -> ShopCustomerPage:
    activity = customer_activity(shop_id)
    query = (
        select(User.id, CustomerProfile.full_name, RationCard.number_suffix,
               activity.c.last_booking_date, activity.c.booking_count)
        .select_from(activity).join(User, User.id == activity.c.customer_id)
        .outerjoin(CustomerProfile, CustomerProfile.user_id == User.id)
        .outerjoin(RationCard, RationCard.user_id == User.id)
        .where(User.is_active.is_(True), User.role == Role.CUSTOMER)
    )
    view_contact = operator.user.role in (Role.GOVERNMENT_ADMIN, Role.SHOP_ADMIN)
    if view_contact:
        query = query.add_columns(User.email, User.phone, CustomerProfile.locality, District.name.label("district"))
        query = query.outerjoin(District, District.id == CustomerProfile.district_id)
    term = q.strip()
    if term:
        conditions = [
            CustomerProfile.full_name.icontains(term, autoescape=True),
            RationCard.number_suffix.icontains(term, autoescape=True),
        ]
        if view_contact:
            conditions.extend([User.email.icontains(term, autoescape=True), User.phone.icontains(term, autoescape=True)])
        query = query.where(or_(*conditions))
    rows = db.execute(query.order_by(
        activity.c.last_booking_date.desc(), User.id,
    ).offset(offset).limit(limit + 1)).mappings().all()
    no_store(response)
    return ShopCustomerPage(
        items=[ShopCustomer(
            id=row["id"], full_name=row["full_name"], masked_card=masked_card(row["number_suffix"]),
            last_booking_date=row["last_booking_date"], booking_count=row["booking_count"],
            contact=CustomerContact(email=row["email"], phone=row["phone"],
                                    locality=row["locality"], district=row["district"]) if view_contact else None,
        ) for row in rows[:limit]],
        has_more=len(rows) > limit,
    )


@router.get("/shops/{shop_id}/bookings")
def shop_bookings(
    shop_id: UUID, operator: ShopOperator, db: DB, response: Response,
    day: DayFilter = None, status: TokenStatus | None = None, limit: PageSize = 20, offset: Offset = 0,
) -> ShopBookingPage:
    now = bookings.now_utc()
    day = day or bookings.service_today(now)
    shop = bookings.shop_for_booking(db, shop_id)
    current_status = effective_status(now)
    query = (
        select(TokenBooking, BookingSlot, CustomerProfile.full_name, RationCard.number_suffix, current_status)
        .select_from(TokenBooking)
        .join(BookingSlot, BookingSlot.id == TokenBooking.slot_id)
        .join(RationCard, RationCard.id == TokenBooking.ration_card_id)
        .outerjoin(CustomerProfile, CustomerProfile.user_id == TokenBooking.customer_id)
        .where(TokenBooking.shop_id == shop_id, TokenBooking.service_date == day)
    )
    if status is not None:
        query = query.where(current_status == status.value)
    rows = db.execute(query.order_by(BookingSlot.starts_at, TokenBooking.daily_number).offset(offset).limit(limit + 1)).all()
    no_store(response)
    return ShopBookingPage(
        date=day, has_more=len(rows) > limit,
        items=[ShopBooking(
            id=booking.id, token_number=bookings.number_label(shop, booking), status=effective,
            starts_at=bookings.utc(slot.starts_at), ends_at=bookings.utc(slot.ends_at),
            customer_name=full_name, masked_card=f"•••• {suffix}",
        ) for booking, slot, full_name, suffix, effective in rows[:limit]],
    )
