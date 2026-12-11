from datetime import date, datetime
from enum import StrEnum
from uuid import UUID, uuid4

from sqlalchemy import Boolean, CheckConstraint, DateTime, Enum, ForeignKey, String, Uuid, func, true
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class Role(StrEnum):
    GOVERNMENT_ADMIN = "GOVERNMENT_ADMIN"
    SHOP_ADMIN = "SHOP_ADMIN"
    SHOP_STAFF = "SHOP_STAFF"
    CUSTOMER = "CUSTOMER"


class CreatedAt:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class User(CreatedAt, Base):
    __tablename__ = "users"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    email: Mapped[str | None] = mapped_column(String(254), unique=True)
    password_hash: Mapped[str | None] = mapped_column(String(255))
    firebase_uid: Mapped[str | None] = mapped_column(String(128), unique=True)
    phone: Mapped[str | None] = mapped_column(String(16), unique=True)
    role: Mapped[Role] = mapped_column(Enum(Role, native_enum=False, create_constraint=True))
    is_active: Mapped[bool] = mapped_column(Boolean, server_default=true())


class District(CreatedAt, Base):
    __tablename__ = "districts"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(100), unique=True)


class Shop(CreatedAt, Base):
    __tablename__ = "ration_shops"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    district_id: Mapped[UUID] = mapped_column(ForeignKey("districts.id"), index=True)
    code: Mapped[str] = mapped_column(String(32), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    locality: Mapped[str | None] = mapped_column(String(100))
    address: Mapped[str | None] = mapped_column(String(240))
    working_hours: Mapped[str | None] = mapped_column(String(120))
    daily_token_limit: Mapped[int] = mapped_column(
        CheckConstraint("daily_token_limit BETWEEN 1 AND 10000", name="ck_shop_token_limit"),
        server_default="120",
    )
    is_active: Mapped[bool] = mapped_column(Boolean, server_default=true())


class ShopAssignment(CreatedAt, Base):
    __tablename__ = "shop_staff"

    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), primary_key=True)
    shop_id: Mapped[UUID] = mapped_column(ForeignKey("ration_shops.id"), primary_key=True, index=True)


class AuthSession(CreatedAt, Base):
    __tablename__ = "auth_sessions"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id"), index=True)
    refresh_digest: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AuditLog(CreatedAt, Base):
    __tablename__ = "audit_logs"

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    actor_id: Mapped[UUID | None] = mapped_column(ForeignKey("users.id"), index=True)
    target_id: Mapped[UUID | None] = mapped_column(Uuid)
    action: Mapped[str] = mapped_column(String(60), index=True)

class PublicStatistics(Base):
    __tablename__ = "public_statistics"

    month: Mapped[date] = mapped_column(primary_key=True)
    distributions: Mapped[int]
    participating_shops: Mapped[int]
    approved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    approved_by: Mapped[UUID] = mapped_column(ForeignKey("users.id"))
    withdrawn_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
