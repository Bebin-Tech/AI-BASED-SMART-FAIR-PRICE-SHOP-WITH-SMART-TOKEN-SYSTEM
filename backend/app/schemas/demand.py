from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel

from app.schemas.inventory import CommodityView


class DemandEstimate(BaseModel):
    method: Literal["recent_average", "ridge_trend"]
    monthly_demand: Decimal
    next_month_demand: Decimal
    months_used: int
    validation_months: int
    mae: Decimal | None
    baseline_mae: Decimal | None
    expected_remaining: Decimal
    shortage_quantity: Decimal
    recommended_replenishment: Decimal
    next_month_shortage_without_deliveries: Decimal


class DemandStock(BaseModel):
    commodity: CommodityView
    on_hand: Decimal
    low_stock_level: Decimal
    low_stock: bool
    distributed_this_month: Decimal
    contiguous_history_months: int
    forecast: DemandEstimate | None


class ForecastPage(BaseModel):
    shop_name: str
    month: date
    as_of: datetime
    items: list[DemandStock]
    has_more: bool


class MonthlyUtilization(BaseModel):
    month: date
    opening: Decimal
    received: Decimal
    adjustments: Decimal
    distributed: Decimal
    closing: Decimal
    utilization_percent: Decimal | None


class CommodityForecast(BaseModel):
    shop_name: str
    month: date
    as_of: datetime
    item: DemandStock
    history: list[MonthlyUtilization]
