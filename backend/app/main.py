import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.exc import SQLAlchemyError

from app.ai.train_wait import training_loop
from app.ai.wait_model import WaitModel
from app.api.auth import router as auth_router
from app.api.booking import router as booking_router
from app.api.customer import router as customer_router
from app.api.demand import router as demand_router
from app.api.engagement import router as engagement_router
from app.api.government import router as government_router
from app.api.audit import router as audit_router
from app.api.household import router as household_router
from app.api.assistant import router as assistant_router
from app.api.transparency import router as transparency_router
from app.api.inventory import router as inventory_router
from app.api.operations import router as operations_router
from app.api.prediction import router as prediction_router
from app.api.queue import router as queue_router
from app.core.config import Settings, load_settings
from app.database.connection import build_engine, check_connection
from app.services.bookings import expiry_loop
from app.services.notifications import reminder_loop
from app.services.queue_feed import QueueFeed

logger = logging.getLogger(__name__)


class ServiceStatus(BaseModel):
    status: str


class Readiness(ServiceStatus):
    database: str


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or load_settings()
    engine = build_engine(settings.database_url)
    wait_model = WaitModel(settings.wait_model_dir)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        stop_expiry = asyncio.Event()
        expiry = asyncio.create_task(expiry_loop(engine, stop_expiry))
        reminders = asyncio.create_task(reminder_loop(engine, stop_expiry))
        training = None
        if wait_model.path is not None and settings.wait_train_seconds:
            training = asyncio.create_task(training_loop(engine, wait_model, stop_expiry, settings.wait_train_seconds))
        try:
            yield
        finally:
            stop_expiry.set()
            await asyncio.gather(expiry, reminders)
            if training:
                await training
            engine.dispose()

    app = FastAPI(title="AI-Based Smart Fair Price Shop with Smart Token System", lifespan=lifespan)
    app.state.engine = engine
    app.state.settings = settings
    app.state.queue_feed = QueueFeed(engine)
    app.state.wait_model = wait_model
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_origins),
        allow_methods=["GET", "POST", "PUT"],
        allow_headers=["Authorization", "Content-Type"],
        allow_credentials=True,
    )
    app.include_router(auth_router)
    app.include_router(customer_router)
    app.include_router(booking_router)
    app.include_router(queue_router)
    app.include_router(operations_router)
    app.include_router(inventory_router)
    app.include_router(prediction_router)
    app.include_router(demand_router)
    app.include_router(engagement_router)
    app.include_router(government_router)
    app.include_router(audit_router)
    app.include_router(household_router)
    app.include_router(assistant_router)
    app.include_router(transparency_router)

    @app.exception_handler(RequestValidationError)
    async def validation_error(_: Request, error: RequestValidationError) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content={"detail": [
                {key: item[key] for key in ("type", "loc", "msg")} for item in error.errors()
            ]},
        )

    @app.get("/api/v1/health/live")
    def live() -> ServiceStatus:
        return ServiceStatus(status="ok")

    @app.get("/api/v1/health/ready", responses={503: {"model": Readiness}})
    def ready(response: Response) -> Readiness:
        try:
            check_connection(engine)
        except SQLAlchemyError:
            logger.warning("Database readiness check failed")
            response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
            return Readiness(status="unavailable", database="unavailable")
        return Readiness(status="ok", database="connected")

    return app


app = create_app()
