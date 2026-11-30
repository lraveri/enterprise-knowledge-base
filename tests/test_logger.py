"""Log output: structured context, JSON lines, one handler however often it is configured."""

import json
import logging

import pytest

from kb.config import Settings
from kb.logger import HANDLER_MARK, configure_logging


def our_handlers() -> list[logging.Handler]:
    return [h for h in logging.getLogger().handlers if getattr(h, HANDLER_MARK, False)]


@pytest.fixture(autouse=True)
def restore_root_logger():
    root = logging.getLogger()
    level = root.level
    yield
    for handler in our_handlers():
        root.removeHandler(handler)
    root.setLevel(level)


def test_json_format_writes_one_object_per_line_with_context(capsys) -> None:
    configure_logging(Settings(log_format="json", log_level="INFO"))
    logging.getLogger("kb.test").info("item indexed", extra={"item_id": "policies:policy:a"})
    line = capsys.readouterr().err.strip().splitlines()[-1]
    record = json.loads(line)
    assert record["message"] == "item indexed"
    assert record["level"] == "INFO" and record["logger"] == "kb.test"
    assert record["item_id"] == "policies:policy:a"


def test_text_format_appends_context(capsys) -> None:
    configure_logging(Settings(log_format="text", log_level="INFO"))
    logging.getLogger("kb.test").warning("source unavailable", extra={"source": "policies"})
    assert "source unavailable source=policies" in capsys.readouterr().err


def test_level_filters_and_reconfiguring_keeps_one_handler(capsys) -> None:
    configure_logging(Settings(log_level="WARNING"))
    configure_logging(Settings(log_level="WARNING"))
    logging.getLogger("kb.test").info("hidden")
    assert len(our_handlers()) == 1
    assert "hidden" not in capsys.readouterr().err


def test_database_url_is_not_printed_with_the_settings() -> None:
    settings = Settings(database_url="postgresql://kb:secret@db/kb")
    assert "secret" not in repr(settings)
    assert settings.database_url.get_secret_value().endswith("@db/kb")
