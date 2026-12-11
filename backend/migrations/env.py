from alembic import context

from app.core.config import load_settings
from app.database.connection import build_engine
from app.models import booking, customer, engagement, inventory, login_throttle, prediction, queue  # Registers domain tables in Base.metadata.
from app.models.identity import Base

settings = load_settings()

if context.is_offline_mode():
    context.configure(url=settings.database_url, target_metadata=Base.metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    engine = build_engine(settings.database_url)
    try:
        with engine.connect() as connection:
            context.configure(connection=connection, target_metadata=Base.metadata)
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()
