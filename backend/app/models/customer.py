from datetime import date, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, Date, DateTime, Float, ForeignKey, Numeric, String, Uuid, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.identity import Base, CreatedAt


class UpdatedAt:
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(),
    )


class CustomerProfile(CreatedAt, UpdatedAt, Base):
    __tablename__ = "customer_profiles"

    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), primary_key=True)
    full_name: Mapped[str] = mapped_column(String(120))
    locality: Mapped[str] = mapped_column(String(100))
    district_id: Mapped[UUID] = mapped_column(ForeignKey("districts.id"), index=True)


class OfficialShop(Base):
    __tablename__ = "official_shops"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    code: Mapped[str] = mapped_column(String(32), unique=True)
    district_id: Mapped[UUID] = mapped_column(ForeignKey("districts.id"), index=True)
    locality: Mapped[str | None] = mapped_column(String(100))
    taluk: Mapped[str | None] = mapped_column(String(100))
    address: Mapped[str | None] = mapped_column(String(240))
    working_hours: Mapped[str | None] = mapped_column(String(120))
    details_source: Mapped[str | None] = mapped_column(String(300))
    latitude: Mapped[float | None] = mapped_column(Float)
    longitude: Mapped[float | None] = mapped_column(Float)


class RationCard(CreatedAt, UpdatedAt, Base):
    __tablename__ = "ration_cards"
    __table_args__ = (CheckConstraint("household_size BETWEEN 1 AND 30", name="ck_ration_cards_household_size"),)

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), unique=True)
    number_digest: Mapped[str] = mapped_column(String(64), unique=True)
    number_suffix: Mapped[str] = mapped_column(String(4))
    household_size: Mapped[int]


class Commodity(CreatedAt, Base):
    __tablename__ = "commodities"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    code: Mapped[str] = mapped_column(String(32), unique=True)
    name: Mapped[str] = mapped_column(String(100))
    name_ta: Mapped[str | None] = mapped_column(String(100))
    unit: Mapped[str] = mapped_column(String(12))


class MonthlyEntitlement(CreatedAt, UpdatedAt, Base):
    __tablename__ = "monthly_entitlements"
    __table_args__ = (
        CheckConstraint(
            "allocated_quantity >= 0 AND distributed_quantity >= 0 AND distributed_quantity <= allocated_quantity",
            name="ck_monthly_entitlements_quantities",
        ),
    )

    ration_card_id: Mapped[UUID] = mapped_column(ForeignKey("ration_cards.id"), primary_key=True)
    month: Mapped[date] = mapped_column(Date, primary_key=True)
    commodity_id: Mapped[UUID] = mapped_column(ForeignKey("commodities.id"), primary_key=True, index=True)
    allocated_quantity: Mapped[Decimal] = mapped_column(Numeric(12, 3))
    distributed_quantity: Mapped[Decimal] = mapped_column(Numeric(12, 3), server_default="0")

class HouseholdRepresentative(CreatedAt, Base):
    __tablename__ = "household_representatives"

    card_id: Mapped[UUID] = mapped_column(ForeignKey("ration_cards.id"), primary_key=True)
    member_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), primary_key=True, index=True)
    active: Mapped[bool] = mapped_column(default=True)
