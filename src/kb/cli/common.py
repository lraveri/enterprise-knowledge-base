"""Helpers shared by the command modules."""

from collections.abc import Iterator
from contextlib import contextmanager

from kb.bootstrap import open_database
from kb.config import get_settings
from kb.storage.database import Database


@contextmanager
def database() -> Iterator[Database]:
    with open_database(get_settings()) as opened:
        yield opened
