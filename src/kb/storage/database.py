"""PostgreSQL access: engine, sessions, repositories, chunk search and schema management (Alembic)."""

from dataclasses import dataclass
from importlib import resources

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import Engine, create_engine, make_url
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import sessionmaker

from kb.errors import SchemaOutdatedError, StoreError
from kb.storage.models import EMBEDDING_DIMENSION, Base
from kb.storage.repositories import (
    AuditRepository,
    ItemRepository,
    PrincipalRepository,
    SyncStateRepository,
)
from kb.storage.search import ChunkSearch

CONNECT_TIMEOUT_SECONDS = 10
DRIVER = "postgresql+psycopg"


@dataclass(frozen=True, slots=True)
class Repositories:
    """The repositories of one database, built together so they share its session factory."""

    items: ItemRepository
    principals: PrincipalRepository
    sync_states: SyncStateRepository
    audit: AuditRepository


def sqlalchemy_url(database_url: str) -> str:
    """Accepts a plain `postgresql://` URL, as in `.env`, and selects the psycopg 3 driver."""
    return make_url(database_url).set(drivername=DRIVER).render_as_string(hide_password=False)


def alembic_config(database_url: str) -> Config:
    config = Config()
    config.set_main_option("script_location", str(resources.files("kb.storage") / "migrations"))
    config.set_main_option("sqlalchemy.url", sqlalchemy_url(database_url).replace("%", "%%"))
    return config


def upgrade(database_url: str, revision: str = "head") -> None:
    command.upgrade(alembic_config(database_url), revision)


def downgrade(database_url: str, revision: str) -> None:
    command.downgrade(alembic_config(database_url), revision)


class Database:
    def __init__(self, database_url: str) -> None:
        self.url = database_url
        self.engine: Engine = create_engine(
            sqlalchemy_url(database_url),
            connect_args={"connect_timeout": CONNECT_TIMEOUT_SECONDS},
            pool_pre_ping=True,
        )
        self.sessions = sessionmaker(self.engine, expire_on_commit=False)

    def repositories(self) -> Repositories:
        return Repositories(
            items=ItemRepository(self.sessions),
            principals=PrincipalRepository(self.sessions),
            sync_states=SyncStateRepository(self.sessions),
            audit=AuditRepository(self.sessions),
        )

    def chunk_search(self) -> ChunkSearch:
        return ChunkSearch(self.sessions)

    def check_embedding_dimension(self, dimension: int) -> None:
        """The vector column has a fixed size; a provider with another size cannot write to it."""
        if dimension != EMBEDDING_DIMENSION:
            raise StoreError(
                f"the chunks table stores {EMBEDDING_DIMENSION}-dimension vectors but the "
                f"embedding provider produces {dimension}"
            )

    def check_schema(self) -> None:
        """Fails fast when the schema is behind the code, instead of failing on the first query."""
        head = ScriptDirectory.from_config(alembic_config(self.url)).get_current_head()
        try:
            with self.engine.connect() as connection:
                current = MigrationContext.configure(connection).get_current_revision()
        except SQLAlchemyError as error:
            raise StoreError(f"PostgreSQL is not reachable: {error}") from error
        if current != head:
            raise SchemaOutdatedError(
                f"database schema is at revision {current or 'none'}, the code expects {head}: "
                "run `kb db upgrade`"
            )

    def reset(self) -> None:
        try:
            with self.sessions.begin() as session:
                for table in reversed(Base.metadata.sorted_tables):
                    session.execute(table.delete())
        except SQLAlchemyError as error:
            raise StoreError(f"reset failed: {error}") from error

    def close(self) -> None:
        self.engine.dispose()
