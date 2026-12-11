"""Publish only explicitly approved, coarse monthly distribution statistics."""

from datetime import date
from hmac import compare_digest
import os
from uuid import UUID

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, NonNegativeInt
from sqlalchemy import distinct, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from app.api.dependencies import DB
from app.api.government import Government
from app.api.operations import no_store
from app.models.booking import TokenBooking
from app.models.identity import AuditLog, PublicStatistics, Role, User
from app.models.engagement import Notification
from app.models.inventory import Distribution
from app.services.bookings import now_utc, service_today
from app.services.demand import shift_month

router = APIRouter(prefix="/api/v1", tags=["transparency"])
MINIMUM_HOUSEHOLDS = 10
PUBLICATION_NOTICE = "publication_eligible"


class Counts(BaseModel):
    model_config = ConfigDict(extra="forbid")
    distributions: NonNegativeInt
    participating_shops: NonNegativeInt | None


class PublicMonth(Counts):
    month: date


def public_view(row: PublicStatistics) -> PublicMonth:
    return PublicMonth(month=row.month, distributions=row.distributions,
                       participating_shops=row.participating_shops or None)


def snapshot(db: DB, month: date) -> Counts | None:
    current = service_today(now_utc()).replace(day=1)
    if month.day != 1 or not shift_month(current, -12) <= month < current:
        raise HTTPException(422, "Choose a completed month within the past year")
    receipts, shops, households = db.execute(select(
        func.count(Distribution.id), func.count(distinct(Distribution.shop_id)),
        func.count(distinct(TokenBooking.ration_card_id)),
    ).join(TokenBooking, TokenBooking.id == Distribution.booking_id).where(Distribution.month == month)).one()
    if households < MINIMUM_HOUSEHOLDS:
        return None
    return Counts(distributions=receipts // 5 * 5, participating_shops=(shops // 5 * 5) or None)


@router.get("/cron/publication-eligibility", include_in_schema=False)
def publication_check(request: Request, db: DB, response: Response):
    secret = os.getenv("CRON_SECRET")
    authorization = request.headers.get("Authorization", "")
    if not secret or not compare_digest(authorization.encode(), f"Bearer {secret}".encode()):
        raise HTTPException(401, "Unauthorized")
    no_store(response)
    now = now_utc()
    current = service_today(now).replace(day=1)
    months = [shift_month(current, -offset) for offset in range(1, 13)]
    processed = set(db.scalars(select(PublicStatistics.month).where(PublicStatistics.month.in_(months))))
    eligible = [month for month in months if month not in processed and snapshot(db, month) is not None]
    admins = db.scalars(select(User.id).where(User.role == Role.GOVERNMENT_ADMIN, User.is_active.is_(True))).all()
    insert = sqlite_insert if db.get_bind().dialect.name == "sqlite" else postgres_insert
    sent = 0
    for month in eligible:
        # Reserved notification target format. The final segment is YYYYMM.
        target = UUID(f"af05ab8d-a7cf-48c5-8305-000000{month:%Y%m}")
        for admin in admins:
            statement = insert(Notification).values(
                user_id=admin, kind=PUBLICATION_NOTICE, target_id=target, event_id=target,
            ).on_conflict_do_nothing(index_elements=["user_id", "kind", "event_id"]).returning(Notification.id)
            sent += db.scalar(statement) is not None
    db.commit()
    return {"months_checked": len(months), "eligible_months": len(eligible), "notifications_created": sent}


@router.get("/public/statistics", response_model=list[PublicMonth])
def approved_statistics(db: DB, response: Response):
    no_store(response)
    return [public_view(row) for row in db.scalars(select(PublicStatistics)
            .where(PublicStatistics.withdrawn_at.is_(None)).order_by(PublicStatistics.month.desc()).limit(12))]


@router.get("/government/transparency/{month}")
def preview(month: date, admin: Government, db: DB, response: Response):
    no_store(response)
    saved = db.get(PublicStatistics, month)
    if saved:
        if saved.withdrawn_at:
            return {"published": None, "candidate": None, "withdrawn": True}
        return {"published": public_view(saved), "candidate": None}
    return {"published": None, "candidate": snapshot(db, month)}


@router.post("/government/transparency/{month}", status_code=201, response_model=PublicMonth)
def publish(month: date, expected: Counts, admin: Government, db: DB, response: Response):
    no_store(response)
    if db.get(PublicStatistics, month):
        raise HTTPException(409, "This month is already published")
    candidate = snapshot(db, month)
    if candidate is None or candidate != expected:
        raise HTTPException(409, "The preview changed or does not meet publication requirements")
    row = PublicStatistics(month=month, distributions=candidate.distributions,
                           participating_shops=candidate.participating_shops or 0,
                           approved_by=admin.user.id, approved_at=now_utc())
    db.add_all([row, AuditLog(actor_id=admin.user.id, action=f"transparency.published.{month:%Y-%m}")])
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "This month is already published") from None
    return public_view(row)


@router.delete("/government/transparency/{month}", status_code=204)
def withdraw(month: date, admin: Government, db: DB):
    row = db.scalar(select(PublicStatistics).where(PublicStatistics.month == month).with_for_update())
    if row is None or row.withdrawn_at:
        raise HTTPException(404, "Published month not found")
    row.withdrawn_at = now_utc()
    db.add(AuditLog(actor_id=admin.user.id, action=f"transparency.withdrawn.{month:%Y-%m}"))
    db.commit()
