"""Logging setup, called once by each entry point.

Logs go to stderr, because stdout carries command output and, for `kb serve`, the MCP protocol.
`text` is for people at a terminal; `json` writes one object per line for log shipping.
"""

import json
import logging
import sys
from datetime import UTC, datetime
from typing import Any

from kb.config import Settings

QUIET_LIBRARIES = ("urllib3", "botocore", "boto3", "httpx", "mcp", "alembic")
RESERVED = set(vars(logging.makeLogRecord({}))) | {"message", "asctime", "taskName"}
HANDLER_MARK = "kb_handler"


class StderrHandler(logging.Handler):
    """Writes to the current `sys.stderr`, so it follows redirection by test runners."""

    def emit(self, record: logging.LogRecord) -> None:
        try:
            sys.stderr.write(self.format(record) + "\n")
        except (OSError, ValueError):
            self.handleError(record)


def context_of(record: logging.LogRecord) -> dict[str, Any]:
    return {key: value for key, value in vars(record).items() if key not in RESERVED}


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            **context_of(record),
        }
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str, ensure_ascii=False)


class TextFormatter(logging.Formatter):
    def __init__(self) -> None:
        super().__init__("%(asctime)s %(levelname)-7s %(name)s: %(message)s", "%H:%M:%S")

    def format(self, record: logging.LogRecord) -> str:
        line = super().format(record)
        context = " ".join(f"{key}={value}" for key, value in context_of(record).items())
        return f"{line} {context}" if context else line


def configure_logging(settings: Settings) -> None:
    """Installs one stderr handler on the root logger; calling it again replaces that handler."""
    handler = StderrHandler()
    handler.setFormatter(JsonFormatter() if settings.log_format == "json" else TextFormatter())
    setattr(handler, HANDLER_MARK, True)
    root = logging.getLogger()
    for existing in [h for h in root.handlers if getattr(h, HANDLER_MARK, False)]:
        root.removeHandler(existing)
    root.addHandler(handler)
    root.setLevel(settings.log_level)
    for name in QUIET_LIBRARIES:
        logging.getLogger(name).setLevel(logging.WARNING)
