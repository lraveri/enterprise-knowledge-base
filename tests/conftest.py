import uuid
from collections.abc import Iterator

import psycopg
import pytest
from psycopg import sql

from kb.config import Settings
from kb.storage.database import Database, Repositories, upgrade
from kb.storage.search import ChunkSearch

COMPOSE_HINT = "start the services with `docker compose up -d`"


@pytest.fixture(scope="session")
def test_database_url() -> Iterator[str]:
    admin_url = Settings().database_url.get_secret_value()
    name = f"kb_test_{uuid.uuid4().hex[:8]}"
    try:
        admin = psycopg.connect(admin_url, autocommit=True)
    except psycopg.OperationalError as error:
        pytest.fail(f"PostgreSQL is not reachable at {admin_url}: {COMPOSE_HINT} ({error})")
    admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    url = admin_url.rsplit("/", 1)[0] + f"/{name}"
    try:
        upgrade(url)
        yield url
    finally:
        admin.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(name)))
        admin.close()


@pytest.fixture(scope="session")
def session_database(test_database_url: str) -> Iterator[Database]:
    database = Database(test_database_url)
    try:
        yield database
    finally:
        database.close()


@pytest.fixture
def database(session_database: Database) -> Database:
    session_database.reset()
    return session_database


@pytest.fixture
def repos(database: Database) -> Repositories:
    return database.repositories()


@pytest.fixture
def chunk_search(database: Database) -> ChunkSearch:
    return database.chunk_search()


@pytest.fixture
def synced(repos: Repositories, chunk_search: ChunkSearch, tmp_path):
    from support.scenarios import copy_sources, make_engine

    sources = copy_sources(tmp_path)
    engine, embedder = make_engine(repos, sources)
    report = engine.run_cycle()
    assert report.ok, report
    return engine, embedder, chunk_search, sources
