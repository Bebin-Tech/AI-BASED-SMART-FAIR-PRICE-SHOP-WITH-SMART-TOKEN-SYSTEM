from sqlalchemy import URL, create_engine, text
from sqlalchemy.engine import Engine


def build_engine(url: str | URL) -> Engine:
    return create_engine(url, pool_pre_ping=True)


def check_connection(engine: Engine) -> None:
    with engine.connect() as connection:
        connection.execute(text("SELECT 1")).scalar_one()
