from datetime import date, datetime
from enum import StrEnum
from uuid import UUID, uuid4

from sqlalchemy import Date, DateTime, Enum, ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.models.identity import Base, CreatedAt


class Notification(CreatedAt, Base):
    __tablename__ = "notifications"
    __table_args__ = (
        UniqueConstraint("user_id", "kind", "event_id"),
        Index("ix_notifications_inbox", "user_id", "created_at", "id"),
        Index("ix_notifications_unread", "user_id", "read_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    kind: Mapped[str] = mapped_column(String(32))
    event_id: Mapped[UUID]
    target_id: Mapped[UUID]
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class RestockAlert(Base):
    __tablename__ = "restock_alerts"
    __table_args__ = (
        UniqueConstraint("shop_id", "card_id", "commodity_id", "month"),
        Index("ix_restock_alerts_stock", "shop_id", "commodity_id", "month"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    shop_id: Mapped[UUID] = mapped_column(ForeignKey("ration_shops.id"))
    card_id: Mapped[UUID] = mapped_column(ForeignKey("ration_cards.id"))
    commodity_id: Mapped[UUID] = mapped_column(ForeignKey("commodities.id"))
    month: Mapped[date] = mapped_column(Date)


class RestockPushDevice(Base):
    __tablename__ = "restock_push_devices"

    endpoint: Mapped[str] = mapped_column(String(1024), primary_key=True)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    p256dh: Mapped[str] = mapped_column(String(100))
    auth: Mapped[str] = mapped_column(String(32))
    language: Mapped[str] = mapped_column(String(2))


class ComplaintStatus(StrEnum):
    OPEN = "OPEN"
    IN_REVIEW = "IN_REVIEW"
    RESOLVED = "RESOLVED"
    CLOSED = "CLOSED"


class ComplaintCategory(StrEnum):
    BOOKING = "BOOKING"
    STOCK = "STOCK"
    SERVICE = "SERVICE"
    OTHER = "OTHER"


class Complaint(CreatedAt, Base):
    __tablename__ = "complaints"
    __table_args__ = (
        Index("ix_complaints_customer_created", "customer_id", "created_at"),
        Index("ix_complaints_shop_created", "shop_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    customer_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    shop_id: Mapped[UUID] = mapped_column(ForeignKey("ration_shops.id"))
    category: Mapped[ComplaintCategory] = mapped_column(Enum(ComplaintCategory, native_enum=False, create_constraint=True))
    suggested_category: Mapped[str | None] = mapped_column(String(16))
    subject: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(Text)
    status: Mapped[ComplaintStatus] = mapped_column(Enum(ComplaintStatus, native_enum=False, create_constraint=True))


class ComplaintResponse(CreatedAt, Base):
    __tablename__ = "complaint_responses"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    complaint_id: Mapped[UUID] = mapped_column(ForeignKey("complaints.id"), index=True)
    author_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    status: Mapped[ComplaintStatus] = mapped_column(Enum(ComplaintStatus, native_enum=False, create_constraint=True))
    message: Mapped[str] = mapped_column(Text)
