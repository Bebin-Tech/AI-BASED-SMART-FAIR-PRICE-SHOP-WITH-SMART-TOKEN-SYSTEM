from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.models.booking import TokenStatus


class AssignedShop(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    name: str
    code: str


class ShopDashboard(BaseModel):
    shop: AssignedShop
    date: date
    customer_count: int
    booking_count: int
    awaiting_arrival_count: int
    cancelled_count: int


class CustomerContact(BaseModel):
    email: str | None
    phone: str | None
    locality: str | None
    district: str | None


class ShopCustomer(BaseModel):
    id: UUID
    full_name: str | None
    masked_card: str | None
    last_booking_date: date
    booking_count: int
    contact: CustomerContact | None = None


class ShopCustomerPage(BaseModel):
    items: list[ShopCustomer]
    has_more: bool


class ShopBooking(BaseModel):
    id: UUID
    token_number: str
    status: TokenStatus
    starts_at: datetime
    ends_at: datetime
    customer_name: str | None
    masked_card: str


class ShopBookingPage(BaseModel):
    date: date
    items: list[ShopBooking]
    has_more: bool
