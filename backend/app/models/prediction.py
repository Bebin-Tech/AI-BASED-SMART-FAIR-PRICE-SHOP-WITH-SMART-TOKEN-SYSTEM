from datetime import datetime
from uuid import UUID

from sqlalchemy import JSON, DateTime, ForeignKey, Index
from sqlalchemy.orm import Mapped, mapped_column

from app.models.identity import Base


class WaitObservation(Base):
    __tablename__ = "ai_prediction_records"
    __table_args__ = (
        Index("ix_wait_observations_shop_hour_time", "shop_id", "hour", "observed_at"),
        Index("ix_wait_observations_time", "observed_at"),
    )

    queue_id: Mapped[UUID] = mapped_column(ForeignKey("queue_records.id"), primary_key=True)
    shop_id: Mapped[UUID] = mapped_column(ForeignKey("ration_shops.id"))
    hour: Mapped[int]
    observed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    features: Mapped[dict] = mapped_column(JSON)
