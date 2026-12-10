from datetime import date, datetime
from enum import StrEnum
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, Date, DateTime, Enum, ForeignKey, Index, UniqueConstraint, Uuid, text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.identity import Base, CreatedAt


class TokenStatus(StrEnum):
    BOOKED = "BOOKED"
    CONFIRMED = "CONFIRMED"
    WAITING = "WAITING"
    NOW_SERVING = "NOW_SERVING"
    COMPLETED = "COMPLETED"
    CANCELLED = "CANCELLED"
    EXPIRED = "EXPIRED"
    NO_SHOW = "NO_SHOW"


ACTIVE = (TokenStatus.BOOKED, TokenStatus.CONFIRMED, TokenStatus.WAITING, TokenStatus.NOW_SERVING)
EXPIRABLE = (TokenStatus.BOOKED, TokenStatus.CONFIRMED)
FREE_CAPACITY = (TokenStatus.CANCELLED, TokenStatus.EXPIRED)
active_condition = text("status IN ('BOOKED', 'CONFIRMED', 'WAITING', 'NOW_SERVING')")


class BookingSlot(CreatedAt, Base):
    __tablename__ = "booking_slots"
    __table_args__ = (
        UniqueConstraint("shop_id", "service_date", "starts_at", name="uq_slot_shop_date_start"),
        CheckConstraint("ends_at > starts_at", name="ck_slot_time_order"),
        CheckConstraint("capacity BETWEEN 1 AND 1000", name="ck_slot_capacity"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    shop_id: Mapped[UUID] = mapped_column(ForeignKey("ration_shops.id"))
    service_date: Mapped[date] = mapped_column(Date)
    starts_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    ends_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    capacity: Mapped[int]


class TokenBooking(CreatedAt, Base):
    __tablename__ = "token_bookings"
    __table_args__ = (
        UniqueConstraint("shop_id", "service_date", "daily_number", name="uq_token_shop_day_number"),
        Index("uq_token_active_customer", "customer_id", unique=True,
              postgresql_where=active_condition, sqlite_where=active_condition),
        Index("ix_token_customer_history", "customer_id", "created_at"),
        Index("ix_token_shop_customer", "shop_id", "customer_id"),
        CheckConstraint("daily_number > 0", name="ck_token_positive_number"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    customer_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    ration_card_id: Mapped[UUID] = mapped_column(ForeignKey("ration_cards.id"), index=True)
    shop_id: Mapped[UUID] = mapped_column(ForeignKey("ration_shops.id"))
    slot_id: Mapped[UUID] = mapped_column(ForeignKey("booking_slots.id"), index=True)
    replaces_id: Mapped[UUID | None] = mapped_column(ForeignKey("token_bookings.id"), unique=True)
    service_date: Mapped[date] = mapped_column(Date)
    daily_number: Mapped[int]
    status: Mapped[TokenStatus] = mapped_column(Enum(
        TokenStatus, name="token_status", native_enum=False, create_constraint=True,
    ))
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
