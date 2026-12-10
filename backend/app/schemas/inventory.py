from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_serializer, field_validator, model_validator

from app.models.inventory import StockKind
from app.schemas.customer import EntitlementItem

Quantity = Annotated[Decimal, Field(max_digits=12, decimal_places=3)]
Nonnegative = Annotated[Quantity, Field(ge=0)]
Positive = Annotated[Quantity, Field(gt=0)]


class Form(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class CommodityNames(Form):
    name: Annotated[str, Field(min_length=1, max_length=100)]
    name_ta: Annotated[str, Field(min_length=1, max_length=100)] | None = None


class CommodityInput(CommodityNames):
    code: Annotated[str, Field(min_length=2, max_length=32, pattern=r"^[A-Z0-9][A-Z0-9-]+$")]
    unit: Annotated[str, Field(min_length=1, max_length=12)]

    @field_validator("code", mode="before")
    @classmethod
    def normalize_code(cls, code):
        return code.strip().upper() if isinstance(code, str) else code


class CommodityView(CommodityInput):
    model_config = ConfigDict(from_attributes=True)

    id: UUID


class CommodityPage(BaseModel):
    items: list[CommodityView]
    has_more: bool


class InventoryInput(Form):
    low_stock_level: Nonnegative


class InventoryItem(BaseModel):
    commodity: CommodityView
    on_hand: Decimal
    low_stock_level: Decimal
    low_stock: bool


class InventoryPage(BaseModel):
    items: list[InventoryItem]
    has_more: bool


class StockInput(Form):
    request_id: UUID
    commodity_id: UUID
    kind: Literal["INCOMING", "ADJUSTMENT"]
    quantity_delta: Quantity
    reason: Annotated[str, Field(min_length=1, max_length=240)]

    @model_validator(mode="after")
    def validate_delta(self):
        if self.quantity_delta == 0 or (self.kind == "INCOMING" and self.quantity_delta < 0):
            raise ValueError("Stock received must be positive and adjustments must be nonzero")
        return self


class StockItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    commodity_id: UUID
    kind: StockKind
    quantity_delta: Decimal
    balance_after: Decimal
    reason: str | None
    distribution_id: UUID | None
    created_at: datetime

    @field_serializer("quantity_delta", "balance_after")
    def format_quantity(self, value: Decimal) -> str:
        return format(value, ".3f")


class StockHistoryItem(StockItem):
    commodity: CommodityView


class StockPage(BaseModel):
    items: list[StockHistoryItem]
    has_more: bool


class AllocationInput(Form):
    commodity_id: UUID
    month: date
    allocated_quantity: Nonnegative


class AllocationPage(BaseModel):
    month: date
    items: list[EntitlementItem]


class DistributionQuantity(Form):
    commodity_id: UUID
    quantity: Positive


class DistributionInput(Form):
    items: Annotated[list[DistributionQuantity], Field(min_length=1, max_length=50)]

    @model_validator(mode="after")
    def distinct_commodities(self):
        if len({item.commodity_id for item in self.items}) != len(self.items):
            raise ValueError("Each commodity may appear only once")
        return self


class DistributionOption(EntitlementItem):
    on_hand: Decimal
    eligible_quantity: Decimal


class DistributionDraft(BaseModel):
    token_number: str
    month: date
    items: list[DistributionOption]


class ReceiptItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    commodity_id: UUID
    commodity_name: str
    commodity_name_ta: str | None
    unit: str
    quantity: Decimal

    @field_serializer("quantity")
    def format_quantity(self, value: Decimal) -> str:
        return format(value, ".3f")


class ReceiptSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    receipt_number: str
    token_number: str
    shop_name: str
    month: date
    created_at: datetime


class Receipt(ReceiptSummary):
    items: list[ReceiptItem]


class ReceiptPage(BaseModel):
    items: list[ReceiptSummary]
    has_more: bool
