from datetime import date
from decimal import Decimal
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.booking import TokenBooking, TokenStatus
from app.models.customer import Commodity, MonthlyEntitlement, RationCard
from app.services.notifications import notify
from app.models.identity import AuditLog, Shop
from app.services.households import eligible_card
from app.models.inventory import Distribution, DistributionItem, Inventory, StockKind, StockTransaction
from app.models.queue import QueueRecord, QueueStatus
from app.schemas.customer import EntitlementItem
from app.schemas.inventory import DistributionDraft, DistributionOption, Receipt, ReceiptItem, ReceiptSummary
from app.services import bookings

MAX_QUANTITY = Decimal("999999999.999")
ZERO = Decimal("0")


def lock_card(db: Session, card_id: UUID) -> None:
    db.execute(select(RationCard.id).where(RationCard.id == card_id).with_for_update()).scalar_one()


def monthly_anchor(month: date) -> date:
    if month.day != 1:
        raise HTTPException(422, "Month must be the first day of a calendar month")
    return month


def entitlement_values(record: MonthlyEntitlement, commodity: Commodity) -> EntitlementItem:
    return EntitlementItem(
        commodity_id=commodity.id, name=commodity.name, name_ta=commodity.name_ta, unit=commodity.unit,
        allocated_quantity=record.allocated_quantity, distributed_quantity=record.distributed_quantity,
        remaining_quantity=record.allocated_quantity - record.distributed_quantity,
    )


def serving_entry(db: Session, shop_id: UUID, entry_id: UUID, *, lock: bool = False):
    if lock:
        entry = db.scalar(select(QueueRecord).where(
            QueueRecord.shop_id == shop_id, QueueRecord.id == entry_id,
        ).with_for_update())
        if entry is None:
            raise HTTPException(404, "Queue entry not found")
        booking = db.scalar(select(TokenBooking).where(
            TokenBooking.id == entry.booking_id, TokenBooking.shop_id == shop_id,
        ).with_for_update())
        if booking is None:
            raise HTTPException(404, "Queue entry not found")
        return entry, booking
    row = db.execute(select(QueueRecord, TokenBooking).join(TokenBooking, TokenBooking.id == QueueRecord.booking_id)
                     .where(QueueRecord.shop_id == shop_id, QueueRecord.id == entry_id,
                            TokenBooking.shop_id == shop_id)).one_or_none()
    if row is None:
        raise HTTPException(404, "Queue entry not found")
    return row


def require_current_service(entry: QueueRecord, booking: TokenBooking, now) -> None:
    if (entry.status != QueueStatus.NOW_SERVING or booking.status != TokenStatus.NOW_SERVING
            or entry.service_date != bookings.service_today(now)):
        raise HTTPException(409, "This customer is not being served")


def allocation_with_stock(db: Session, booking: TokenBooking, month: date):
    return (
        select(MonthlyEntitlement, Commodity, Inventory)
        .select_from(MonthlyEntitlement)
        .join(Commodity, Commodity.id == MonthlyEntitlement.commodity_id)
        .outerjoin(Inventory, (Inventory.shop_id == booking.shop_id)
                   & (Inventory.commodity_id == MonthlyEntitlement.commodity_id))
        .where(MonthlyEntitlement.ration_card_id == booking.ration_card_id, MonthlyEntitlement.month == month)
    )


def distribution_draft(db: Session, shop: Shop, entry_id: UUID) -> DistributionDraft:
    entry, booking = serving_entry(db, shop.id, entry_id)
    require_current_service(entry, booking, bookings.now_utc())
    month = booking.service_date.replace(day=1)
    options = []
    for allocation, commodity, stock in db.execute(allocation_with_stock(db, booking, month).order_by(Commodity.name)):
        values = entitlement_values(allocation, commodity)
        on_hand = stock.on_hand if stock else ZERO
        options.append(DistributionOption(
            **values.model_dump(), on_hand=on_hand, eligible_quantity=min(on_hand, values.remaining_quantity),
        ))
    return DistributionDraft(token_number=bookings.number_label(shop, booking), month=month, items=options)


def receipt_summary(transaction: Distribution) -> ReceiptSummary:
    return ReceiptSummary(
        id=transaction.id, receipt_number=transaction.receipt_number, token_number=transaction.token_number,
        shop_name=transaction.shop_name, month=transaction.month, created_at=bookings.utc(transaction.created_at),
    )


def receipt_for(db: Session, transaction: Distribution) -> Receipt:
    items = db.scalars(select(DistributionItem).where(
        DistributionItem.distribution_id == transaction.id,
    ).order_by(DistributionItem.commodity_name, DistributionItem.commodity_id))
    return Receipt(
        **receipt_summary(transaction).model_dump(),
        items=[ReceiptItem.model_validate(item) for item in items],
    )


def distribute(db: Session, shop_id: UUID, entry_id: UUID, actor_id: UUID, amounts: dict[UUID, Decimal]) -> Receipt:
    # All stock, queue, and allocation writes acquire the shop lock before a card lock.
    shop = bookings.shop_for_booking(db, shop_id, lock=True)
    _, candidate = serving_entry(db, shop_id, entry_id)
    lock_card(db, candidate.ration_card_id)
    entry, booking = serving_entry(db, shop_id, entry_id, lock=True)
    existing = db.scalar(select(Distribution).where(Distribution.booking_id == booking.id))
    if existing:
        recorded = dict(db.execute(select(DistributionItem.commodity_id, DistributionItem.quantity)
                                  .where(DistributionItem.distribution_id == existing.id)).all())
        if recorded != amounts:
            raise HTTPException(409, "Distribution already recorded with different quantities")
        return receipt_for(db, existing)

    now = bookings.now_utc()
    require_current_service(entry, booking, now)
    eligible_card(db, booking.ration_card_id, booking.customer_id)
    now = bookings.now_utc()
    require_current_service(entry, booking, now)
    month = booking.service_date.replace(day=1)
    available = {commodity.id: (allocation, commodity, stock)
                 for allocation, commodity, stock in db.execute(
                     allocation_with_stock(db, booking, month).where(Commodity.id.in_(amounts)),
                 )}
    for commodity_id, quantity in amounts.items():
        if commodity_id not in available:
            raise HTTPException(409, "Quantity exceeds the remaining entitlement")
        allocation, _, stock = available[commodity_id]
        if quantity > allocation.allocated_quantity - allocation.distributed_quantity:
            raise HTTPException(409, "Quantity exceeds the remaining entitlement")
        if stock is None or quantity > stock.on_hand:
            raise HTTPException(409, "Quantity exceeds the available stock")

    token_number = bookings.number_label(shop, booking)
    transaction = Distribution(
        booking_id=booking.id, shop_id=shop.id, actor_id=actor_id, month=month,
        token_number=token_number, receipt_number=f"R-{token_number}", shop_name=shop.name,
    )
    db.add(transaction)
    db.flush()
    for commodity_id, quantity in amounts.items():
        allocation, commodity, stock = available[commodity_id]
        stock.on_hand -= quantity
        allocation.distributed_quantity += quantity
        db.add_all([
            DistributionItem(distribution_id=transaction.id, commodity_id=commodity_id,
                             commodity_name=commodity.name, commodity_name_ta=commodity.name_ta,
                             unit=commodity.unit, quantity=quantity),
            StockTransaction(shop_id=shop.id, commodity_id=commodity_id, actor_id=actor_id,
                             distribution_id=transaction.id, kind=StockKind.DISTRIBUTION,
                             quantity_delta=-quantity, balance_after=stock.on_hand),
        ])
    booking.status = TokenStatus.COMPLETED
    entry.status = QueueStatus.COMPLETED
    entry.finished_at = now
    notify(db, booking.customer_id, "distribution_completed", transaction.id)
    db.add(AuditLog(actor_id=actor_id, target_id=transaction.id, action="distribution.completed"))
    result = receipt_for(db, transaction)
    db.commit()
    return result
