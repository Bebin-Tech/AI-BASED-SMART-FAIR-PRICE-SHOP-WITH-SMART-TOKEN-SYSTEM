from datetime import datetime, timedelta
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel

from app.ai.features import collect_features, congestion
from app.ai.wait_model import MINIMUM_REAL_SAMPLES, count_recorded
from app.api.booking import own_booking
from app.api.customer import Customer
from app.api.dependencies import DB, Principal, require_roles
from app.api.operations import no_store
from app.models.identity import Role
from app.models.queue import QueueStatus
from app.services import bookings, queues

router = APIRouter(prefix="/api/v1", tags=["waiting-time prediction"])
Government = Annotated[Principal, Depends(require_roles(Role.GOVERNMENT_ADMIN))]


class WaitEstimate(BaseModel):
    source: Literal["recorded", "simulated", "fallback"]
    estimated_minutes: float
    service_starts_at: datetime
    congestion: Literal["LOW", "MODERATE", "HIGH"]
    validation_error_p90_minutes: float | None


class ModelReport(BaseModel):
    source: Literal["recorded", "simulated"]
    trained_at: datetime
    training_rows: int
    validation_rows: int
    mae: float
    fallback_mae: float
    rmse: float
    r_squared: float | None
    p90_error: float
    prediction_enabled: bool


class WaitModelStatus(BaseModel):
    recorded_waits: int
    minimum_training_waits: int
    model: ModelReport | None


@router.get("/customer/bookings/{token_id}/wait-estimate")
def customer_wait_estimate(
    token_id: UUID, customer: Customer, db: DB, request: Request, response: Response,
) -> WaitEstimate | None:
    no_store(response)
    booking, _, shop = own_booking(db, customer, token_id)
    now = bookings.now_utc()
    snapshot = queues.read_snapshot(db, shop.id, booking.service_date, now)
    entry = snapshot.by_booking.get(token_id)
    if entry is None or entry.status != QueueStatus.WAITING:
        return None
    features = collect_features(
        db, shop.id, now, waiting=snapshot.overview.waiting_count, ahead=snapshot.positions[token_id] - 1,
    )
    minutes, source, validation_error = request.app.state.wait_model.predict(features)
    return WaitEstimate(
        source=source, estimated_minutes=round(minutes, 1), service_starts_at=now + timedelta(minutes=minutes),
        congestion=congestion(features),
        validation_error_p90_minutes=round(validation_error, 1) if validation_error is not None else None,
    )


@router.get("/analytics/wait-model")
def model_status(admin: Government, db: DB, request: Request, response: Response) -> WaitModelStatus:
    no_store(response)
    artifact = request.app.state.wait_model.load()
    return WaitModelStatus(
        recorded_waits=count_recorded(db), minimum_training_waits=MINIMUM_REAL_SAMPLES,
        model=ModelReport.model_validate(artifact.summary()) if artifact else None,
    )
