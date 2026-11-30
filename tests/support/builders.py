"""Builds services from repositories the way `kb.bootstrap` does, for tests."""

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sqlalchemy import select

from kb.authorization.service import AuthorizationService
from kb.ingestion.connectors import DirectoryConnector, PolicyConnector
from kb.ingestion.models import CycleReport, SourceReport
from kb.ingestion.service import ContentSyncService, DirectorySyncService, run_cycle
from kb.models import ItemId
from kb.providers.protocols import EmbeddingProvider
from kb.retrieval.service import RetrievalService
from kb.storage.database import Database
from kb.storage.models import ChunkRow


def make_retrieval(
    repos: Any, search: Any, embedder: EmbeddingProvider, **options: Any
) -> RetrievalService:
    options.setdefault("freshness_slo_seconds", 900)
    return RetrievalService(
        AuthorizationService(repos.principals, repos.items),
        repos.items,
        repos.sync_states,
        search,
        embedder,
        **options,
    )


@dataclass
class Sync:
    """The two sync services over a copy of the sources, as `kb sync` builds them."""

    directory: DirectorySyncService
    content: ContentSyncService

    def run_cycle(self) -> CycleReport:
        return run_cycle(self.directory, self.content)

    def reembed(self) -> SourceReport:
        return self.content.reembed()


def make_sync(repos: Any, embedder: EmbeddingProvider, sources: Path) -> Sync:
    return Sync(
        DirectorySyncService(
            DirectoryConnector(sources / "directory" / "employees.json"),
            repos.principals,
            repos.sync_states,
        ),
        ContentSyncService(
            PolicyConnector(sources / "policies"), repos.items, repos.sync_states, embedder
        ),
    )


@dataclass(frozen=True)
class StoredChunk:
    chunk_id: str
    content_version: int
    text: str
    embedding: tuple[float, ...]


def stored_chunks(database: Database) -> dict[ItemId, list[StoredChunk]]:
    """Every stored chunk, with its embedding, grouped by item."""
    chunks: dict[ItemId, list[StoredChunk]] = {}
    with database.sessions() as session:
        rows = session.execute(
            select(
                ChunkRow.item_id,
                ChunkRow.chunk_id,
                ChunkRow.content_version,
                ChunkRow.text,
                ChunkRow.embedding,
            ).order_by(ChunkRow.chunk_id)
        )
        for item_id, chunk_id, version, text, embedding in rows:
            chunks.setdefault(ItemId(item_id), []).append(
                StoredChunk(chunk_id, version, text, tuple(float(x) for x in embedding))
            )
    return chunks
