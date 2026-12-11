from dataclasses import dataclass
from datetime import date, datetime
from uuid import UUID

from sqlalchemy import case, distinct, extract, func, select
from sqlalchemy.orm import Session

from app.api.operations import effective_status
from app.models.booking import ACTIVE, BookingSlot, TokenBooking, TokenStatus
from app.models.customer import CustomerProfile
from app.models.engagement import Complaint, ComplaintStatus
from app.models.identity import District, Role, Shop, User
from app.models.inventory import Distribution, DistributionItem, Inventory
from app.models.customer import Commodity
from app.models.queue import QueueRecord, QueueStatus
from app.schemas.government import GovernmentOverview, ReportRow, StockTotal, TrendPoint
from app.services.bookings import service_today, utc


@dataclass(frozen=True)
class Scope:
    start: date
    end: date
    district_id: UUID | None
    shop_id: UUID | None
    commodity_id: UUID | None
    status: TokenStatus | None
    group: str


def build_report(db: Session, scope: Scope, now: datetime, limit: int, offset: int = 0) -> GovernmentOverview:
    today = service_today(now)
    shops = select(Shop.id, Shop.name, Shop.code, Shop.is_active, District.name.label("district"),
        District.id.label("district_id")).join(District, District.id == Shop.district_id)
    if scope.district_id:
        shops = shops.where(Shop.district_id == scope.district_id)
    if scope.shop_id:
        shops = shops.where(Shop.id == scope.shop_id)
    shops = shops.cte("scoped_shops")

    status = effective_status(now)
    all_bookings = select(TokenBooking.id, TokenBooking.shop_id, TokenBooking.customer_id,
        TokenBooking.service_date, status.label("status")).join(
        BookingSlot, BookingSlot.id == TokenBooking.slot_id,
    ).join(shops, shops.c.id == TokenBooking.shop_id)
    if scope.status:
        all_bookings = all_bookings.where(status == scope.status.value)
    all_bookings = all_bookings.cte("scoped_bookings")
    booked = select(all_bookings).where(all_bookings.c.service_date.between(scope.start, scope.end)).cte("range_bookings")
    bc = booked.c
    counts = dict(db.execute(select(bc.status, func.count()).group_by(bc.status)).all())
    booking_by_shop = select(
        bc.shop_id, func.count().label("bookings"),
        func.sum(case((bc.status == TokenStatus.COMPLETED, 1), else_=0)).label("completed"),
        func.sum(case((bc.status.in_(ACTIVE), 1), else_=0)).label("pending"),
        func.sum(case((bc.status == TokenStatus.CANCELLED, 1), else_=0)).label("cancelled"),
    ).group_by(bc.shop_id).subquery()

    distributions = select(Distribution.id, bc.shop_id, bc.service_date).join(booked, booked.c.id == Distribution.booking_id)
    if scope.commodity_id:
        distributions = distributions.join(DistributionItem, DistributionItem.distribution_id == Distribution.id).where(
            DistributionItem.commodity_id == scope.commodity_id)
    distributions = distributions.cte("scoped_distributions")
    dc = distributions.c
    distribution_by_shop = select(dc.shop_id, func.count().label("distributions")).group_by(dc.shop_id).subquery()
    inventory = select(Inventory.shop_id, Inventory.on_hand, Inventory.low_stock_level, Commodity.unit).join(
        Commodity, Commodity.id == Inventory.commodity_id,
    ).join(shops, shops.c.id == Inventory.shop_id).where(shops.c.is_active.is_(True))
    if scope.commodity_id:
        inventory = inventory.where(Inventory.commodity_id == scope.commodity_id)
    inventory = inventory.cte("scoped_stock")
    ic = inventory.c
    low_by_shop = select(ic.shop_id, func.count().label("low_stock")).where(
        ic.on_hand <= ic.low_stock_level).group_by(ic.shop_id).subquery()
    complaints_by_shop = select(Complaint.shop_id, func.count().label("open_complaints")).where(
        Complaint.status.in_([ComplaintStatus.OPEN, ComplaintStatus.IN_REVIEW]),
    ).group_by(Complaint.shop_id).subquery()

    operands = {
        "shops": func.count(shops.c.id),
        "active_shops": func.coalesce(func.sum(case((shops.c.is_active, 1), else_=0)), 0),
        "bookings": func.coalesce(func.sum(booking_by_shop.c.bookings), 0),
        "completed": func.coalesce(func.sum(booking_by_shop.c.completed), 0),
        "pending": func.coalesce(func.sum(booking_by_shop.c.pending), 0),
        "cancelled": func.coalesce(func.sum(booking_by_shop.c.cancelled), 0),
        "distributions": func.coalesce(func.sum(distribution_by_shop.c.distributions), 0),
        "open_complaints": func.coalesce(func.sum(complaints_by_shop.c.open_complaints), 0),
        "low_stock": func.coalesce(func.sum(low_by_shop.c.low_stock), 0),
    }
    totals = select(*(value.label(name) for name, value in operands.items())).select_from(shops)
    for metric in (booking_by_shop, distribution_by_shop, complaints_by_shop, low_by_shop):
        totals = totals.outerjoin(metric, metric.c.shop_id == shops.c.id)
    snapshot = ReportRow(name="Total", district="", **db.execute(totals).mappings().one())
    if scope.group == "district":
        rows = totals.add_columns(shops.c.district.label("name"), shops.c.district).group_by(
            shops.c.district, shops.c.district_id).order_by(shops.c.district, shops.c.district_id)
        group_count = select(func.count(distinct(shops.c.district_id)))
    else:
        rows = totals.add_columns(shops.c.name, shops.c.code, shops.c.district).group_by(
            shops.c.name, shops.c.code, shops.c.district, shops.c.id).order_by(shops.c.district, shops.c.name, shops.c.id)
        group_count = select(func.count()).select_from(shops)

    customer_query = select(func.count()).select_from(User).where(User.role == Role.CUSTOMER, User.is_active.is_(True))
    if scope.shop_id:
        customer_query = customer_query.where(User.id.in_(select(TokenBooking.customer_id).where(
            TokenBooking.shop_id.in_(select(shops.c.id)))))
    elif scope.district_id:
        customer_query = customer_query.join(CustomerProfile, CustomerProfile.user_id == User.id).where(
            CustomerProfile.district_id == scope.district_id)

    queue_query = select(QueueRecord).join(shops, shops.c.id == QueueRecord.shop_id)
    waiting = db.scalar(queue_query.with_only_columns(func.count()).where(
        QueueRecord.service_date == today, QueueRecord.status == QueueStatus.WAITING, shops.c.is_active.is_(True)))
    observed = db.execute(queue_query.with_only_columns(QueueRecord.called_at, QueueRecord.checked_in_at).where(
        QueueRecord.service_date.between(scope.start, scope.end), QueueRecord.called_at >= QueueRecord.checked_in_at,
    ).order_by(QueueRecord.called_at.desc(), QueueRecord.id).limit(500)).all()
    wait_total = sum((utc(called) - utc(checked)).total_seconds() / 60 for called, checked in observed)
    stock = [StockTotal(unit=unit, quantity=quantity) for unit, quantity in db.execute(
        select(ic.unit, func.sum(ic.on_hand)).group_by(ic.unit).order_by(ic.unit))]
    return GovernmentOverview(
        start=scope.start, end=scope.end, today=today, customers=db.scalar(customer_query),
        todays_bookings=db.scalar(select(func.count()).select_from(all_bookings).where(all_bookings.c.service_date == today)),
        waiting=waiting, observed_wait_minutes=round(wait_total / len(observed), 1) if observed else None,
        observed_wait_samples=len(observed), snapshot=snapshot, status_counts=counts, stock=stock,
        trend=monthly_trend(db, booked, distributions, scope), total_rows=db.scalar(group_count),
        items=[ReportRow(**row) for row in db.execute(rows.limit(limit).offset(offset)).mappings()],
    )


def monthly_trend(db: Session, booked, distributed, scope: Scope) -> list[TrendPoint]:
    booking_date = booked.c.service_date
    booking_month = (extract("year", booking_date), extract("month", booking_date))
    booking_counts = {(int(year), int(month)): (customers, bookings) for year, month, customers, bookings in db.execute(
        select(*booking_month, func.count(distinct(booked.c.customer_id)), func.count()).group_by(*booking_month))}
    distribution_date = distributed.c.service_date
    distribution_month = (extract("year", distribution_date), extract("month", distribution_date))
    distribution_counts = {(int(year), int(month)): count for year, month, count in db.execute(
        select(*distribution_month, func.count()).group_by(*distribution_month))}
    trend = []
    year, month = scope.start.year, scope.start.month
    while (year, month) <= (scope.end.year, scope.end.month):
        customers, bookings = booking_counts.get((year, month), (0, 0))
        trend.append(TrendPoint(month=date(year, month, 1), customers=customers, bookings=bookings,
            distributions=distribution_counts.get((year, month), 0)))
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    return trend
