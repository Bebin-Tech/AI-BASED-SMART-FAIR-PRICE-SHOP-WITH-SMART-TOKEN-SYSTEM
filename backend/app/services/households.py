from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.customer import HouseholdRepresentative, RationCard
from app.models.identity import Role, User


def eligible_card(db: Session, card_id: UUID, collector: UUID, *, lock=False) -> RationCard:
    query = select(RationCard).where(RationCard.id == card_id)
    if lock:
        query = query.with_for_update()
    card = db.scalar(query)
    member = db.get(User, collector)
    if card and member and member.is_active and member.role == Role.CUSTOMER:
        if card.user_id == collector:
            return card
        owner = db.get(User, card.user_id)
        grant = db.get(HouseholdRepresentative, (card.id, collector))
        if owner and owner.is_active and owner.role == Role.CUSTOMER and grant and grant.active:
            return card
    raise HTTPException(403, "Household collection is not authorized")
