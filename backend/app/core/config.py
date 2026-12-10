import os
from dataclasses import dataclass

from sqlalchemy import URL


@dataclass(frozen=True)
class Settings:
    database_url: str | URL
    cors_origins: tuple[str, ...]


def load_settings() -> Settings:
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        database_url = URL.create(
            "postgresql+psycopg",
            username=os.getenv("POSTGRES_USER", "fair_price"),
            password=os.getenv("POSTGRES_PASSWORD"),
            host=os.getenv("POSTGRES_HOST", "localhost"),
            port=int(os.getenv("POSTGRES_PORT", "5432")),
            database=os.getenv("POSTGRES_DB", "fair_price"),
        )
    origins = os.getenv("CORS_ORIGINS", "http://localhost:5173")
    return Settings(database_url, tuple(origin.strip() for origin in origins.split(",") if origin.strip()))
