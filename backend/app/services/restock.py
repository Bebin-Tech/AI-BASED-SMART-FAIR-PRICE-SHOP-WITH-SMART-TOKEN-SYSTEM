from datetime import date
from decimal import Decimal
from uuid import UUID

from sqlalchemy import and_, delete, select
from sqlalchemy.orm import Session

from app.models.customer import MonthlyEntitlement, RationCard
from app.models.engagement import RestockAlert
from app.models.identity import User
from app.services.notifications import notify


def notify_restock(db: Session, shop_id: UUID, commodity_id: UUID, month: date, balance: Decimal) -> tuple[UUID, ...]:
    """Deliver one-shot alerts inside the stock transaction, under the shop lock."""
    for_stock = (RestockAlert.shop_id == shop_id, RestockAlert.commodity_id == commodity_id)
    db.execute(delete(RestockAlert).where(*for_stock, RestockAlert.month < month))
    remaining = MonthlyEntitlement.allocated_quantity - MonthlyEntitlement.distributed_quantity
    alerts = db.execute(
        select(RestockAlert.id, RationCard.user_id)
        .join(RationCard, RationCard.id == RestockAlert.card_id)
        .join(User, User.id == RationCard.user_id)
        .join(MonthlyEntitlement, and_(
            MonthlyEntitlement.ration_card_id == RestockAlert.card_id,
            MonthlyEntitlement.commodity_id == RestockAlert.commodity_id,
            MonthlyEntitlement.month == RestockAlert.month,
        ))
        .where(*for_stock, RestockAlert.month == month, User.is_active.is_(True), remaining > 0, remaining <= balance)
    ).all()
    for alert_id, user_id in alerts:
        notify(db, user_id, "restock_ready", shop_id, event_id=alert_id)
    if alerts:
        db.execute(delete(RestockAlert).where(RestockAlert.id.in_([row.id for row in alerts])))
    return tuple({row.user_id for row in alerts})
