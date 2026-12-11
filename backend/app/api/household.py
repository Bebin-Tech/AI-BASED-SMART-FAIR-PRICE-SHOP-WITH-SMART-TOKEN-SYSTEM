from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Response
from sqlalchemy import func, select, update

from app.api.customer import Customer
from app.api.dependencies import DB
from app.api.operations import no_store
from app.models.booking import TokenBooking, TokenStatus
from app.models.customer import Commodity, HouseholdRepresentative, MonthlyEntitlement, RationCard
from app.models.identity import AuditLog, Role, User
from app.models.inventory import Distribution, DistributionItem
from app.services.bookings import now_utc, service_today
from app.services.households import eligible_card

router = APIRouter(prefix="/api/v1/customer/household", tags=["households"])


@router.get("")
def households(customer: Customer, db: DB, response: Response):
    no_store(response)
    user = customer.user.id
    owned = db.scalar(select(RationCard).where(RationCard.user_id == user))
    grants = db.scalars(select(RationCard).join(HouseholdRepresentative).join(User, User.id == RationCard.user_id)
        .where(HouseholdRepresentative.member_id == user, HouseholdRepresentative.active.is_(True),
               User.is_active.is_(True), User.role == Role.CUSTOMER).order_by(RationCard.id)).all()
    members = [] if not owned else db.scalars(select(HouseholdRepresentative).where(
        HouseholdRepresentative.card_id == owned.id, HouseholdRepresentative.active.is_(True)
    ).order_by(HouseholdRepresentative.member_id)).all()
    return {"account_id": user, "owned_card": owned.id if owned else None,
            "members": [member.member_id for member in members],
            "delegated_cards": [{"id": card.id, "suffix": card.number_suffix} for card in grants]}


@router.put("/members/{member_id}/{operation}")
def manage_member(member_id: UUID, operation: Literal["grant", "revoke"], customer: Customer, db: DB):
    card = db.scalar(select(RationCard).where(RationCard.user_id == customer.user.id).with_for_update())
    if card is None or member_id == customer.user.id:
        raise HTTPException(422, "Choose an eligible separate customer account")
    grant = db.get(HouseholdRepresentative, (card.id, member_id))
    if operation == "grant":
        member = db.get(User, member_id)
        if member is None or not member.is_active or member.role != Role.CUSTOMER:
            raise HTTPException(422, "Choose an eligible separate customer account")
        if grant and grant.active:
            return {"active": True}
        count = db.scalar(select(func.count()).select_from(HouseholdRepresentative).where(
            HouseholdRepresentative.card_id == card.id, HouseholdRepresentative.active.is_(True)))
        if count >= card.household_size - 1:
            raise HTTPException(409, "Household representative limit reached")
        if grant is None:
            grant = HouseholdRepresentative(card_id=card.id, member_id=member_id)
            db.add(grant)
        grant.active = True
    else:
        if grant is None or not grant.active:
            return {"active": False}
        grant.active = False
        db.execute(update(TokenBooking).where(
            TokenBooking.ration_card_id == card.id, TokenBooking.customer_id == member_id,
            TokenBooking.status == TokenStatus.BOOKED,
        ).values(status=TokenStatus.CANCELLED, cancelled_at=now_utc()))
    db.add(AuditLog(actor_id=customer.user.id, target_id=member_id, action=f"household.{operation}"))
    db.commit()
    return {"active": grant.active}


@router.get("/{card_id}/records")
def records(card_id: UUID, customer: Customer, db: DB, response: Response):
    card = eligible_card(db, card_id, customer.user.id)
    no_store(response)
    month = service_today(now_utc()).replace(day=1)
    entitlements = db.execute(select(MonthlyEntitlement, Commodity).join(Commodity).where(
        MonthlyEntitlement.ration_card_id == card_id, MonthlyEntitlement.month == month,
    ).order_by(Commodity.name)).all()
    receipts = select(Distribution, TokenBooking.customer_id).join(TokenBooking).where(TokenBooking.ration_card_id == card_id)
    if card.user_id != customer.user.id:
        receipts = receipts.where(TokenBooking.customer_id == customer.user.id)
    recent = db.execute(receipts.order_by(Distribution.created_at.desc(), Distribution.id).limit(50)).all()
    collected = select(TokenBooking.customer_id, DistributionItem.commodity_id, func.sum(DistributionItem.quantity)).join(
        Distribution, Distribution.id == DistributionItem.distribution_id).join(TokenBooking).where(
        TokenBooking.ration_card_id == card_id, Distribution.month == month)
    if card.user_id != customer.user.id:
        collected = collected.where(TokenBooking.customer_id == customer.user.id)
    totals = db.execute(collected.group_by(TokenBooking.customer_id, DistributionItem.commodity_id)).all()
    return {"month": month, "entitlements": [
        {"commodity_id": commodity.id, "commodity": commodity.name, "unit": commodity.unit, "allocated": str(row.allocated_quantity),
         "distributed": str(row.distributed_quantity), "remaining": str(row.allocated_quantity - row.distributed_quantity),
         "by_member": [{"member_id": member, "quantity": str(quantity)} for member, commodity_id, quantity in totals
                       if commodity_id == commodity.id]}
        for row, commodity in entitlements],
        "collections": [{"id": row.id, "member_id": member, "number": row.receipt_number, "at": row.created_at}
                        for row, member in recent]}
