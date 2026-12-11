from datetime import date
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel

from app.models.booking import TokenStatus


class DirectoryEntry(BaseModel):
    id: UUID
    name: str


class ShopOption(DirectoryEntry):
    code: str
    district_id: UUID
    is_active: bool


class ReportDirectory(BaseModel):
    districts: list[DirectoryEntry]
    shops: list[ShopOption]
    commodities: list[DirectoryEntry]
    today: date


class ReportRow(BaseModel):
    name: str
    code: str | None = None
    district: str
    shops: int
    active_shops: int
    bookings: int
    completed: int
    pending: int
    cancelled: int
    distributions: int
    open_complaints: int
    low_stock: int


class TrendPoint(BaseModel):
    month: date
    customers: int
    bookings: int
    distributions: int


class StockTotal(BaseModel):
    unit: str
    quantity: Decimal


class GovernmentOverview(BaseModel):
    start: date
    end: date
    today: date
    customers: int
    todays_bookings: int
    waiting: int
    observed_wait_minutes: float | None
    observed_wait_samples: int
    snapshot: ReportRow
    status_counts: dict[TokenStatus, int]
    stock: list[StockTotal]
    trend: list[TrendPoint]
    items: list[ReportRow]
    total_rows: int
