"""Alembic environment: runs the migrations online against the configured database."""

from alembic import context
from sqlalchemy import create_engine

from kb.storage.models import Base


def run_migrations() -> None:
    engine = create_engine(context.config.get_main_option("sqlalchemy.url") or "")
    with engine.connect() as connection:
        context.configure(connection=connection, target_metadata=Base.metadata)
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


run_migrations()
