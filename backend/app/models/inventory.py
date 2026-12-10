from datetime import date
from decimal import Decimal
from enum import StrEnum
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, Date, Enum, ForeignKey, Index, Numeric, String, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.models.customer import UpdatedAt
from app.models.identity import Base, CreatedAt


class StockKind(StrEnum):
    INCOMING = "INCOMING"
    ADJUSTMENT = "ADJUSTMENT"
    DISTRIBUTION = "DISTRIBUTION"


class Inventory(CreatedAt, UpdatedAt, Base):
    __tablename__ = "stock_inventory"
    __table_args__ = (
        CheckConstraint("on_hand >= 0 AND low_stock_level >= 0", name="ck_inventory_nonnegative"),
    )

    shop_id: Mapped[UUID] = mapped_column(ForeignKey("ration_shops.id"), primary_key=True)
    commodity_id: Mapped[UUID] = mapped_column(ForeignKey("commodities.id"), primary_key=True, index=True)
    on_hand: Mapped[Decimal] = mapped_column(Numeric(12, 3), server_default="0")
    low_stock_level: Mapped[Decimal] = mapped_column(Numeric(12, 3), server_default="0")


class Distribution(CreatedAt, Base):
    __tablename__ = "distribution_transactions"
    __table_args__ = (
        Index("ix_distribution_shop_created", "shop_id", "created_at"),
        Index("ix_distribution_shop_month", "shop_id", "month"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    booking_id: Mapped[UUID] = mapped_column(ForeignKey("token_bookings.id"), unique=True)
    shop_id: Mapped[UUID] = mapped_column(ForeignKey("ration_shops.id"))
    actor_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    month: Mapped[date] = mapped_column(Date)
    receipt_number: Mapped[str] = mapped_column(String(80), unique=True)
    token_number: Mapped[str] = mapped_column(String(72))
    shop_name: Mapped[str] = mapped_column(String(120))


class DistributionItem(Base):
    __tablename__ = "distribution_items"
    __table_args__ = (CheckConstraint("quantity > 0", name="ck_distribution_item_positive"),)

    distribution_id: Mapped[UUID] = mapped_column(ForeignKey("distribution_transactions.id"), primary_key=True)
    commodity_id: Mapped[UUID] = mapped_column(ForeignKey("commodities.id"), primary_key=True, index=True)
    commodity_name: Mapped[str] = mapped_column(String(100))
    commodity_name_ta: Mapped[str | None] = mapped_column(String(100))
    unit: Mapped[str] = mapped_column(String(12))
    quantity: Mapped[Decimal] = mapped_column(Numeric(12, 3))


class StockTransaction(CreatedAt, Base):
    __tablename__ = "stock_transactions"
    __table_args__ = (
        UniqueConstraint("shop_id", "request_id", name="uq_stock_shop_request"),
        UniqueConstraint("distribution_id", "commodity_id", name="uq_stock_distribution_commodity"),
        CheckConstraint("quantity_delta <> 0 AND balance_after >= 0", name="ck_stock_movement_quantities"),
        CheckConstraint(
            "(kind = 'INCOMING' AND quantity_delta > 0 AND request_id IS NOT NULL AND distribution_id IS NULL) OR "
            "(kind = 'ADJUSTMENT' AND request_id IS NOT NULL AND distribution_id IS NULL) OR "
            "(kind = 'DISTRIBUTION' AND quantity_delta < 0 AND request_id IS NULL AND distribution_id IS NOT NULL)",
            name="ck_stock_movement_kind",
        ),
        Index("ix_stock_shop_commodity_time", "shop_id", "commodity_id", "created_at"),
        Index("ix_stock_shop_created", "shop_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    shop_id: Mapped[UUID] = mapped_column(ForeignKey("ration_shops.id"))
    commodity_id: Mapped[UUID] = mapped_column(ForeignKey("commodities.id"))
    actor_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    distribution_id: Mapped[UUID | None] = mapped_column(ForeignKey("distribution_transactions.id"))
    request_id: Mapped[UUID | None] = mapped_column(Uuid)
    kind: Mapped[StockKind] = mapped_column(Enum(
        StockKind, name="stock_kind", native_enum=False, create_constraint=True,
    ))
    quantity_delta: Mapped[Decimal] = mapped_column(Numeric(12, 3))
    balance_after: Mapped[Decimal] = mapped_column(Numeric(12, 3))
    reason: Mapped[str | None] = mapped_column(String(240))
