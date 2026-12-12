from datetime import date
from decimal import Decimal
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response
from sqlalchemy import exists, or_, select
from sqlalchemy.exc import IntegrityError

from app.api.booking import ShopAdmin, ShopOperator
from app.api.customer import Customer, Offset, PageSize
from app.api.dependencies import DB, Current, Principal, check_shop_access, require_roles
from app.api.operations import no_store
from app.models.booking import TokenBooking
from app.models.customer import Commodity, MonthlyEntitlement, RationCard
from app.models.identity import AuditLog, Role
from app.models.inventory import Distribution, Inventory, StockTransaction
from app.schemas.inventory import (
    AllocationInput, AllocationPage, CommodityInput, CommodityNames, CommodityPage, CommodityView, DistributionDraft,
    DistributionInput, InventoryInput, InventoryItem, InventoryPage, Receipt, ReceiptPage, ReceiptSummary,
    StockHistoryItem, StockInput, StockItem, StockPage,
)
from app.schemas.customer import EntitlementItem
from app.services import bookings, inventory
from app.services.restock import notify_restock
from app.services.web_push import send_restock_push

router = APIRouter(prefix="/api/v1", tags=["inventory and distribution"])
Government = Annotated[Principal, Depends(require_roles(Role.GOVERNMENT_ADMIN))]


def get_commodity(db: DB, commodity_id: UUID) -> Commodity:
    commodity = db.get(Commodity, commodity_id)
    if commodity is None:
        raise HTTPException(404, "Commodity not found")
    return commodity


@router.get("/catalog/commodities")
def commodities(principal: Current, db: DB, limit: PageSize = 50, offset: Offset = 0) -> CommodityPage:
    rows = list(db.scalars(select(Commodity).order_by(Commodity.name, Commodity.id).offset(offset).limit(limit + 1)))
    return CommodityPage(items=rows[:limit], has_more=len(rows) > limit)


@router.post("/catalog/commodities", status_code=201)
def create_commodity(data: CommodityInput, government: Government, db: DB) -> CommodityView:
    commodity = Commodity(**data.model_dump())
    db.add(commodity)
    try:
        db.flush()
        db.add(AuditLog(actor_id=government.user.id, target_id=commodity.id, action="commodity.created"))
        result = CommodityView.model_validate(commodity)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Commodity code already exists") from None
    return result


@router.put("/catalog/commodities/{commodity_id}")
def update_commodity(commodity_id: UUID, data: CommodityNames, government: Government, db: DB) -> CommodityView:
    commodity = get_commodity(db, commodity_id)
    commodity.name = data.name
    commodity.name_ta = data.name_ta
    db.add(AuditLog(actor_id=government.user.id, target_id=commodity.id, action="commodity.updated"))
    result = CommodityView.model_validate(commodity)
    db.commit()
    return result


def stock_view(stock: Inventory, commodity: Commodity) -> InventoryItem:
    return InventoryItem(
        commodity=CommodityView.model_validate(commodity), on_hand=stock.on_hand,
        low_stock_level=stock.low_stock_level, low_stock=stock.on_hand <= stock.low_stock_level,
    )


@router.get("/shops/{shop_id}/inventory")
def shop_inventory(
    shop_id: UUID, operator: ShopOperator, db: DB, response: Response, limit: PageSize = 20, offset: Offset = 0,
) -> InventoryPage:
    rows = db.execute(select(Inventory, Commodity).join(Commodity).where(Inventory.shop_id == shop_id)
                      .order_by(Commodity.name, Commodity.id).offset(offset).limit(limit + 1)).all()
    no_store(response)
    return InventoryPage(items=[stock_view(*row) for row in rows[:limit]], has_more=len(rows) > limit)


@router.put("/shops/{shop_id}/inventory/{commodity_id}")
def configure_inventory(
    shop_id: UUID, commodity_id: UUID, data: InventoryInput, admin: ShopAdmin, operator: ShopOperator, db: DB,
) -> InventoryItem:
    bookings.shop_for_booking(db, shop_id, lock=True)
    commodity = get_commodity(db, commodity_id)
    stock = db.get(Inventory, (shop_id, commodity_id))
    if stock is None:
        stock = Inventory(shop_id=shop_id, commodity_id=commodity_id, on_hand=Decimal(0))
        db.add(stock)
    stock.low_stock_level = data.low_stock_level
    db.add(AuditLog(actor_id=admin.user.id, target_id=commodity_id, action="inventory.configured"))
    result = stock_view(stock, commodity)
    db.commit()
    return result


@router.get("/shops/{shop_id}/stock-transactions")
def shop_stock_history(
    shop_id: UUID, operator: ShopOperator, db: DB, response: Response,
    commodity_id: UUID | None = None, limit: PageSize = 20, offset: Offset = 0,
) -> StockPage:
    query = select(StockTransaction, Commodity).join(Commodity).where(StockTransaction.shop_id == shop_id)
    if commodity_id is not None:
        query = query.where(StockTransaction.commodity_id == commodity_id)
    rows = db.execute(query.order_by(StockTransaction.created_at.desc(), StockTransaction.id.desc())
                      .offset(offset).limit(limit + 1)).all()
    no_store(response)
    return StockPage(items=[
        StockHistoryItem(**StockItem.model_validate(row).model_dump(), commodity=CommodityView.model_validate(commodity))
        for row, commodity in rows[:limit]
    ], has_more=len(rows) > limit)


@router.post("/shops/{shop_id}/stock-transactions")
def record_stock(
    shop_id: UUID, data: StockInput, admin: ShopAdmin, operator: ShopOperator, db: DB,
    request: Request, background: BackgroundTasks,
) -> StockItem:
    bookings.shop_for_booking(db, shop_id, lock=True)
    prior = db.scalar(select(StockTransaction).where(
        StockTransaction.shop_id == shop_id, StockTransaction.request_id == data.request_id,
    ))
    if prior:
        if (prior.commodity_id, prior.kind, prior.quantity_delta, prior.reason) != (
            data.commodity_id, data.kind, data.quantity_delta, data.reason,
        ):
            raise HTTPException(409, "Stock request already recorded with different values")
        return StockItem.model_validate(prior)
    stock = db.get(Inventory, (shop_id, data.commodity_id))
    if stock is None:
        raise HTTPException(404, "Set up stock for this commodity first")
    balance = stock.on_hand + data.quantity_delta
    if balance < 0:
        raise HTTPException(409, "Stock cannot become negative")
    if balance > inventory.MAX_QUANTITY:
        raise HTTPException(422, "Stock exceeds the maximum supported quantity")
    stock.on_hand = balance
    transaction = StockTransaction(shop_id=shop_id, actor_id=admin.user.id, balance_after=balance, **data.model_dump())
    db.add(transaction)
    db.flush()
    db.add(AuditLog(actor_id=admin.user.id, target_id=transaction.id, action="stock.updated"))
    recipients = ()
    if data.quantity_delta > 0:
        month = bookings.service_today(bookings.now_utc()).replace(day=1)
        recipients = notify_restock(db, shop_id, data.commodity_id, month, balance)
    result = StockItem.model_validate(transaction)
    db.commit()
    if recipients:
        background.add_task(send_restock_push, request.app.state.engine, recipients)
    return result


def card_for_shop_customer(db: DB, shop_id: UUID, customer_id: UUID) -> RationCard:
    card = db.scalar(select(RationCard).where(RationCard.user_id == customer_id, exists(
        select(TokenBooking.id).where(TokenBooking.shop_id == shop_id, TokenBooking.customer_id == customer_id,
                                      TokenBooking.ration_card_id == RationCard.id),
    )))
    if card is None:
        raise HTTPException(404, "Customer ration card not found at this shop")
    return card


@router.get("/shops/{shop_id}/customers/{customer_id}/allocations")
def customer_allocations(
    shop_id: UUID, customer_id: UUID, admin: ShopAdmin, operator: ShopOperator, db: DB,
    response: Response, month: date | None = None,
) -> AllocationPage:
    selected = inventory.monthly_anchor(month) if month else bookings.service_today(bookings.now_utc()).replace(day=1)
    card = card_for_shop_customer(db, shop_id, customer_id)
    rows = db.execute(select(MonthlyEntitlement, Commodity).join(Commodity).where(
        MonthlyEntitlement.ration_card_id == card.id, MonthlyEntitlement.month == selected,
    ).order_by(Commodity.name, Commodity.id))
    no_store(response)
    return AllocationPage(month=selected, items=[inventory.entitlement_values(*row) for row in rows])


@router.put("/shops/{shop_id}/customers/{customer_id}/allocations")
def set_allocation(
    shop_id: UUID, customer_id: UUID, data: AllocationInput, admin: ShopAdmin, operator: ShopOperator, db: DB,
) -> EntitlementItem:
    month = inventory.monthly_anchor(data.month)
    bookings.shop_for_booking(db, shop_id, lock=True)
    card = card_for_shop_customer(db, shop_id, customer_id)
    inventory.lock_card(db, card.id)
    commodity = get_commodity(db, data.commodity_id)
    record = db.get(MonthlyEntitlement, (card.id, month, commodity.id))
    if record is None:
        record = MonthlyEntitlement(ration_card_id=card.id, month=month, commodity_id=commodity.id,
                                    allocated_quantity=data.allocated_quantity, distributed_quantity=Decimal(0))
        db.add(record)
    elif data.allocated_quantity < record.distributed_quantity:
        raise HTTPException(409, "Allocation cannot be below the quantity already distributed")
    else:
        record.allocated_quantity = data.allocated_quantity
    db.add(AuditLog(actor_id=admin.user.id, target_id=card.id, action="entitlement.allocated"))
    result = inventory.entitlement_values(record, commodity)
    db.commit()
    return result


@router.get("/shops/{shop_id}/queue/{entry_id}/distribution")
def distribution_draft(shop_id: UUID, entry_id: UUID, operator: ShopOperator, db: DB, response: Response) -> DistributionDraft:
    no_store(response)
    return inventory.distribution_draft(db, bookings.shop_for_booking(db, shop_id), entry_id)


@router.post("/shops/{shop_id}/queue/{entry_id}/distribution")
def record_distribution(
    shop_id: UUID, entry_id: UUID, data: DistributionInput, operator: ShopOperator, db: DB, response: Response,
) -> Receipt:
    no_store(response)
    try:
        return inventory.distribute(db, shop_id, entry_id, operator.user.id,
                                    {item.commodity_id: item.quantity for item in data.items})
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Distribution conflicts with a recorded transaction") from None


def receipt_list(db: DB, query, limit: int, offset: int) -> ReceiptPage:
    rows = list(db.scalars(query.order_by(Distribution.created_at.desc(), Distribution.id.desc())
                           .offset(offset).limit(limit + 1)))
    return ReceiptPage(
        items=[inventory.receipt_summary(row) for row in rows[:limit]], has_more=len(rows) > limit,
    )


@router.get("/customer/distributions")
def customer_distributions(
    customer: Customer, db: DB, response: Response, limit: PageSize = 20, offset: Offset = 0,
) -> ReceiptPage:
    no_store(response)
    return receipt_list(db, select(Distribution).join(TokenBooking).where(
        or_(TokenBooking.customer_id == customer.user.id, TokenBooking.ration_card_id.in_(
            select(RationCard.id).where(RationCard.user_id == customer.user.id))),
    ), limit, offset)


@router.get("/shops/{shop_id}/distributions")
def shop_distributions(
    shop_id: UUID, operator: ShopOperator, db: DB, response: Response, limit: PageSize = 20, offset: Offset = 0,
) -> ReceiptPage:
    no_store(response)
    return receipt_list(db, select(Distribution).where(Distribution.shop_id == shop_id), limit, offset)


@router.get("/distributions/{distribution_id}/receipt")
def distribution_receipt(distribution_id: UUID, principal: Current, db: DB, response: Response) -> Receipt:
    query = select(Distribution).where(Distribution.id == distribution_id)
    if principal.user.role == Role.CUSTOMER:
        query = query.join(TokenBooking).where(or_(TokenBooking.customer_id == principal.user.id,
            TokenBooking.ration_card_id.in_(select(RationCard.id).where(RationCard.user_id == principal.user.id))))
    transaction = db.scalar(query)
    if transaction is None:
        raise HTTPException(404, "Receipt not found")
    if principal.user.role != Role.CUSTOMER:
        check_shop_access(transaction.shop_id, principal, db)
    no_store(response)
    return inventory.receipt_for(db, transaction)
