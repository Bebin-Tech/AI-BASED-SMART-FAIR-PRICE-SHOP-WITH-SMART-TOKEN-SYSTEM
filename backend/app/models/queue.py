from datetime import date, datetime
from enum import StrEnum
from uuid import UUID, uuid4

from sqlalchemy import Date, DateTime, Enum, ForeignKey, Index, Uuid, text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.identity import Base, CreatedAt


class QueueStatus(StrEnum):
    WAITING = "WAITING"
    NOW_SERVING = "NOW_SERVING"
    COMPLETED = "COMPLETED"
    NO_SHOW = "NO_SHOW"


RUNNING = (QueueStatus.WAITING, QueueStatus.NOW_SERVING)
serving_condition = text("status = 'NOW_SERVING'")


class QueueRecord(CreatedAt, Base):
    __tablename__ = "queue_records"
    __table_args__ = (
        Index("ix_queue_shop_day_fifo", "shop_id", "service_date", "status", "checked_in_at"),
        Index("ix_queue_shop_finished_at", "shop_id", "finished_at"),
        Index("uq_queue_serving_shop_day", "shop_id", "service_date", unique=True,
              postgresql_where=serving_condition, sqlite_where=serving_condition),
    )

    id: Mapped[UUID] = mapped_column(Uuid, primary_key=True, default=uuid4)
    booking_id: Mapped[UUID] = mapped_column(ForeignKey("token_bookings.id"), unique=True)
    shop_id: Mapped[UUID] = mapped_column(ForeignKey("ration_shops.id"))
    service_date: Mapped[date] = mapped_column(Date, index=True)
    status: Mapped[QueueStatus] = mapped_column(Enum(
        QueueStatus, name="queue_status", native_enum=False, create_constraint=True,
    ))
    checked_in_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    called_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
