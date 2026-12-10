import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Response, status
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import Settings, load_settings
from app.database.connection import build_engine, check_connection

logger = logging.getLogger(__name__)


class ServiceStatus(BaseModel):
    status: str


class Readiness(ServiceStatus):
    database: str


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or load_settings()
    engine = build_engine(settings.database_url)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        try:
            yield
        finally:
            engine.dispose()

    app = FastAPI(title="AI-Based Smart Fair Price Shop with Smart Token System", lifespan=lifespan)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_origins),
        allow_methods=["GET"],
        allow_headers=["Authorization"],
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
