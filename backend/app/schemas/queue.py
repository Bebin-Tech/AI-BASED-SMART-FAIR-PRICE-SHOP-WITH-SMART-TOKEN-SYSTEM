from datetime import date
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict

from app.models.queue import QueueStatus


class QueueToken(BaseModel):
    token_number: str
    status: QueueStatus
    delayed: bool


class OperatorToken(QueueToken):
    id: UUID


class QueueOverview(BaseModel):
    shop_name: str
    date: date
    waiting_count: int
    completed_count: int
    delayed_count: int


class OperatorQueue(QueueOverview):
    serving: OperatorToken | None
    next: OperatorToken | None
    waiting: list[OperatorToken]


class CustomerQueue(QueueOverview):
    serving: QueueToken | None
    next: QueueToken | None
    own_token: QueueToken | None
    position: int | None


class FinishService(BaseModel):
    model_config = ConfigDict(extra="forbid")

    disposition: Literal["COMPLETED", "NO_SHOW"]
