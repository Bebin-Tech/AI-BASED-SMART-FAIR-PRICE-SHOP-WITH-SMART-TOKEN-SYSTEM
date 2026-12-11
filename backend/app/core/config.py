import os
from dataclasses import dataclass

from sqlalchemy import URL


@dataclass(frozen=True)
class Settings:
    database_url: str | URL
    cors_origins: tuple[str, ...]
    jwt_secret: str = ""
    secure_cookies: bool = True
    firebase_project_id: str = ""
    ration_card_key: str = ""
    token_qr_key: str = ""
    wait_model_dir: str | None = None
    wait_train_seconds: int = 120


def load_settings() -> Settings:
    database_url = os.getenv("DATABASE_URL")
    if database_url and database_url.startswith(("postgresql://", "postgres://")):
        database_url = "postgresql+psycopg://" + database_url.split("://", 1)[1]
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
    return Settings(
        database_url=database_url,
        cors_origins=tuple(origin.strip() for origin in origins.split(",") if origin.strip()),
        jwt_secret=os.getenv("JWT_SECRET", ""),
        secure_cookies=os.getenv("AUTH_SECURE_COOKIES", "true").lower() != "false",
        firebase_project_id=os.getenv("FIREBASE_PROJECT_ID", ""),
        ration_card_key=os.getenv("RATION_CARD_KEY", ""),
        token_qr_key=os.getenv("TOKEN_QR_KEY", ""),
        wait_model_dir=os.getenv("WAIT_MODEL_DIR") or None,
        wait_train_seconds=max(0, int(os.getenv("WAIT_TRAIN_SECONDS", "120"))),
    )
