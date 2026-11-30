"""Schema management: `kb db upgrade` and the refusal to run on an outdated schema."""

import uuid
from collections.abc import Iterator

import psycopg
import pytest
from psycopg import sql
from typer.testing import CliRunner

from kb.bootstrap import open_database
from kb.cli.app import app, main
from kb.config import Settings, get_settings
from kb.errors import SchemaOutdatedError

pytestmark = pytest.mark.integration


@pytest.fixture
def empty_database_url() -> Iterator[str]:
    admin_url = Settings().database_url.get_secret_value()
    name = f"kb_empty_{uuid.uuid4().hex[:8]}"
    with psycopg.connect(admin_url, autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
        try:
            yield admin_url.rsplit("/", 1)[0] + f"/{name}"
        finally:
            admin.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(name)))


@pytest.fixture
def settings_for(monkeypatch: pytest.MonkeyPatch, empty_database_url: str) -> Iterator[str]:
    monkeypatch.setenv("DATABASE_URL", empty_database_url)
    monkeypatch.setenv("PROVIDER", "fake")
    get_settings.cache_clear()
    yield empty_database_url
    get_settings.cache_clear()


def test_runtime_refuses_an_outdated_schema(empty_database_url: str) -> None:
    settings = Settings(database_url=empty_database_url, provider="fake")
    with pytest.raises(SchemaOutdatedError, match="kb db upgrade"), open_database(settings):
        pass


def test_cli_reports_an_outdated_schema_in_one_line(
    settings_for: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr("sys.argv", ["kb", "status"])
    with pytest.raises(SystemExit) as exit_info:
        main()
    assert exit_info.value.code == 1
    assert "error: database schema is at revision none" in capsys.readouterr().err


def test_db_upgrade_creates_the_schema(settings_for: str) -> None:
    result = CliRunner().invoke(app, ["db", "upgrade"])
    assert result.exit_code == 0, result.output
    assert "up to date" in result.output
    with open_database(Settings(database_url=settings_for, provider="fake")) as database:
        database.check_schema()
