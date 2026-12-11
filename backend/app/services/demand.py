from collections import defaultdict
from dataclasses import asdict
from datetime import UTC, date, datetime, time
from decimal import Decimal
from uuid import UUID

from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session

from app.ai.demand_model import forecast
from app.models.customer import Commodity
from app.models.inventory import Distribution, DistributionItem, Inventory, StockKind, StockTransaction
from app.schemas.demand import DemandEstimate, DemandStock, MonthlyUtilization
from app.schemas.inventory import CommodityView
from app.services import bookings

HISTORY_MONTHS = 12
ZERO = Decimal("0.000")


def shift_month(month: date, offset: int) -> date:
    year, zero_based_month = divmod(month.year * 12 + month.month - 1 + offset, 12)
    return date(year, zero_based_month + 1, 1)


def month_start(month: date) -> datetime:
    return datetime.combine(month, time.min, bookings.SHOP_TIME).astimezone(UTC)


def trailing_history(history: dict[date, Decimal], month: date) -> tuple[Decimal, ...]:
    ordered = []
    for offset in range(1, HISTORY_MONTHS + 1):
        value = history.get(shift_month(month, -offset))
        if value is None:
            break
        ordered.append(value)
    return tuple(reversed(ordered))


def stock_estimate(stock: Inventory, commodity: Commodity, history: dict[date, Decimal], month: date) -> DemandStock:
    completed = trailing_history(history, month)
    current = history.get(month, ZERO)
    projection = forecast(completed)
    estimate = None
    if projection:
        remaining = max(ZERO, projection.monthly_demand - current)
        estimate = DemandEstimate(
            **asdict(projection), expected_remaining=remaining,
            shortage_quantity=max(ZERO, remaining - stock.on_hand),
            recommended_replenishment=max(ZERO, remaining + stock.low_stock_level - stock.on_hand),
            next_month_shortage_without_deliveries=max(
                ZERO, projection.next_month_demand - max(ZERO, stock.on_hand - remaining),
            ),
        )
    return DemandStock(
        commodity=CommodityView.model_validate(commodity), on_hand=stock.on_hand, low_stock_level=stock.low_stock_level,
        low_stock=stock.on_hand <= stock.low_stock_level,
        distributed_this_month=current, contiguous_history_months=len(completed), forecast=estimate,
    )


def forecast_page(
    db: Session, shop_id: UUID, month: date, *,
    search: str = "", commodity_id: UUID | None = None, limit: int = 20, offset: int = 0,
) -> tuple[list[DemandStock], bool]:
    # The dated distributions and current on-hand quantity use the same SQL snapshot.
    query = select(Inventory.commodity_id).join(Commodity).where(Inventory.shop_id == shop_id)
    if commodity_id is not None:
        query = query.where(Inventory.commodity_id == commodity_id)
    if term := search.strip():
        query = query.where(or_(*(column.icontains(term, autoescape=True) for column in (
            Commodity.name, Commodity.name_ta, Commodity.code,
        ))))
    selected = query.order_by(Commodity.name, Commodity.id).offset(offset).limit(limit + 1).cte("forecast_inventory")
    history = (
        select(DistributionItem.commodity_id, Distribution.month.label("period"),
               func.sum(DistributionItem.quantity).label("distributed"))
        .select_from(DistributionItem).join(Distribution, Distribution.id == DistributionItem.distribution_id)
        .join(selected, selected.c.commodity_id == DistributionItem.commodity_id)
        .where(Distribution.shop_id == shop_id, Distribution.month >= shift_month(month, -HISTORY_MONTHS),
               Distribution.month <= month)
        .group_by(DistributionItem.commodity_id, Distribution.month)
        .subquery()
    )
    rows = db.execute(
        select(Inventory, Commodity, history.c.period, history.c.distributed).select_from(Inventory)
        .join(selected, selected.c.commodity_id == Inventory.commodity_id)
        .join(Commodity, Commodity.id == Inventory.commodity_id)
        .outerjoin(history, history.c.commodity_id == Inventory.commodity_id)
        .where(Inventory.shop_id == shop_id)
        .order_by(Commodity.name, Commodity.id)
    )
    stock_rows = {}
    periods = defaultdict(dict)
    for stock, item, period, distributed in rows:
        stock_rows[item.id] = (stock, item)
        if period is not None:
            periods[item.id][period] = distributed
    items = list(stock_rows.items())
    return [stock_estimate(stock, item, periods[key], month) for key, (stock, item) in items[:limit]], len(items) > limit


def utilization(
    db: Session, shop_id: UUID, commodity_id: UUID, month: date,
) -> list[MonthlyUtilization]:
    stock = db.get(Inventory, (shop_id, commodity_id))
    if stock is None:
        return []
    months = [shift_month(month, offset) for offset in range(-HISTORY_MONTHS, 0)]
    opening = case(
        (StockTransaction.created_at < month_start(months[0]), "opening"),
        *((StockTransaction.created_at < month_start(shift_month(period, 1)), period.isoformat()) for period in months),
        else_=None,
    ).label("period")
    by_month = defaultdict(dict)
    rows = db.execute(
        select(opening, StockTransaction.kind, func.sum(StockTransaction.quantity_delta))
        .where(StockTransaction.shop_id == shop_id, StockTransaction.commodity_id == commodity_id,
               StockTransaction.created_at < month_start(month))
        .group_by(opening, StockTransaction.kind)
    )
    for period, kind, total in rows:
        by_month[period][kind] = total
    beginning = sum(by_month["opening"].values(), ZERO)
    started = min(
        [bookings.utc(stock.created_at).astimezone(bookings.SHOP_TIME).date().replace(day=1)]
        + [period for period in months if period.isoformat() in by_month]
    )
    result = []
    for period in months:
        if period < started:
            continue
        movements = by_month[period.isoformat()]
        received = movements.get(StockKind.INCOMING, ZERO)
        adjustments = movements.get(StockKind.ADJUSTMENT, ZERO)
        distributed = -movements.get(StockKind.DISTRIBUTION, ZERO)
        available = beginning + received + adjustments
        closing = available - distributed
        result.append(MonthlyUtilization(
            month=period, opening=beginning, received=received, adjustments=adjustments, distributed=distributed,
            closing=closing, utilization_percent=(distributed * 100 / available).quantize(Decimal("0.1")) if available > 0 else None,
        ))
        beginning = closing
    return result
