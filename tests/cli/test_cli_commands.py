"""The `kb` commands end to end, in process, on the throw-away database."""

import json
from collections.abc import Iterator
from pathlib import Path

import pytest
from support.sources import copy_sources
from typer.testing import CliRunner, Result

from kb.cli.app import app
from kb.config import get_settings
from kb.storage.database import Database

pytestmark = pytest.mark.integration

GOLDEN = Path(__file__).resolve().parents[2] / "eval" / "golden.yaml"


@pytest.fixture
def kb(monkeypatch: pytest.MonkeyPatch, database: Database, tmp_path: Path) -> Iterator[CliRunner]:
    monkeypatch.setenv("DATABASE_URL", database.url)
    monkeypatch.setenv("SOURCES_DIR", str(copy_sources(tmp_path)))
    monkeypatch.setenv("PROVIDER", "fake")
    get_settings.cache_clear()
    yield CliRunner()
    CliRunner().invoke(app, ["reset", "--yes"])
    get_settings.cache_clear()


def run(runner: CliRunner, *args: str) -> Result:
    result = runner.invoke(app, list(args))
    assert result.exit_code == 0, result.output
    return result


def test_sync_status_reembed_and_reset(kb: CliRunner) -> None:
    assert "cycle finished" in run(kb, "sync").output
    status = run(kb, "status").output
    assert "policies" in status and "chunks: 0" not in status
    assert "re-embedded" in run(kb, "reembed").output
    assert run(kb, "reset", "--yes").output.strip() == "knowledge base reset"
    assert "chunks: 0" in run(kb, "status").output


def test_reset_needs_confirmation(kb: CliRunner) -> None:
    result = kb.invoke(app, ["reset"])
    assert result.exit_code == 1


def test_eval_writes_the_report(kb: CliRunner, tmp_path: Path) -> None:
    run(kb, "sync")
    report_path = tmp_path / "report.json"
    output = run(kb, "eval", "--golden", str(GOLDEN), "--output", str(report_path)).output
    assert "leaks=0" in output
    assert json.loads(report_path.read_text())["summary"]["leaks"] == 0
