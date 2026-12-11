from datetime import date, datetime, time
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, SecretStr, model_validator

from app.models.booking import TokenStatus


class SlotInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    date: date
    start: time
    end: time
    capacity: Annotated[int, Field(strict=True, ge=1, le=1000)]

    @model_validator(mode="after")
    def validate_window(self):
        if self.start.tzinfo or self.end.tzinfo:
            raise ValueError("Slot times use the local shop timezone")
        if self.start.second or self.end.second or self.start.microsecond or self.end.microsecond:
            raise ValueError("Slot times use whole minutes")
        if self.end <= self.start:
            raise ValueError("Slot end must be after the start on the same day")
        return self


class DailyLimit(BaseModel):
    model_config = ConfigDict(extra="forbid")

    daily_limit: Annotated[int, Field(strict=True, ge=1, le=10000)]


class SlotView(BaseModel):
    id: UUID
    starts_at: datetime
    ends_at: datetime
    capacity: int
    available: int
    estimated_wait_minutes: int | None = None
    recommended: bool = False


class SlotDay(BaseModel):
    date: date
    shop_name: str
    daily_limit: int
    items: list[SlotView]


class BookingInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    slot_id: UUID
    household_card_id: UUID | None = None


class BookingView(BaseModel):
    id: UUID
    shop_id: UUID
    shop_name: str
    token_number: str
    status: TokenStatus
    service_date: date
    starts_at: datetime
    ends_at: datetime
    can_manage: bool
    has_qr: bool
    replaces_id: UUID | None


class BookingPage(BaseModel):
    items: list[BookingView]
    has_more: bool


class QRInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: Annotated[SecretStr, Field(min_length=1, max_length=1024)]


class VerifiedToken(BaseModel):
    id: UUID
    token_number: str
    status: TokenStatus
    confirmed_at: datetime
