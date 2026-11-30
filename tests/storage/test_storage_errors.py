"""Database errors leave the storage package as StoreError, whatever the driver raised."""

from datetime import date

import pytest

from kb.errors import StoreError
from kb.models import group_principal
from kb.storage.database import Database
from kb.storage.search import ChunkFilter

UNREACHABLE = "postgresql://kb:kb@127.0.0.1:1/kb"


def test_search_errors_become_store_errors() -> None:
    database = Database(UNREACHABLE)
    chunk_filter = ChunkFilter([group_principal("all-employees")], date(2026, 11, 27))
    try:
        with pytest.raises(StoreError, match="chunk search"):
            database.chunk_search().search_lexical("leave", chunk_filter, 5)
    finally:
        database.close()


def test_unreachable_database_is_a_store_error() -> None:
    database = Database(UNREACHABLE)
    try:
        with pytest.raises(StoreError, match="not reachable"):
            database.check_schema()
    finally:
        database.close()
