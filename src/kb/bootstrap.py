"""Composition root: builds providers, repositories and services from the settings.

It is the only module that chooses implementations. Each entry point asks only for what it needs:
`kb status` opens the database but builds no model provider, `kb ask` builds a chat provider but
opens no database. The database is opened in a context manager, so it is closed even when the
start-up fails halfway, for example on an outdated schema.
"""

from collections.abc import Iterator
from contextlib import contextmanager

from kb.authorization.service import AuthorizationService
from kb.config import Settings
from kb.ingestion.connectors import DirectoryConnector, PolicyConnector
from kb.ingestion.service import ContentSyncService, DirectorySyncService
from kb.providers.protocols import ChatProvider, EmbeddingProvider, RerankProvider
from kb.retrieval.service import RetrievalService
from kb.storage.database import Database, upgrade


def upgrade_database(settings: Settings) -> None:
    upgrade(settings.database_url.get_secret_value())


@contextmanager
def open_database(settings: Settings) -> Iterator[Database]:
    """The database, checked to be at the latest schema revision; closed on exit or failure."""
    database = Database(settings.database_url.get_secret_value())
    try:
        database.check_schema()
        yield database
    finally:
        database.close()


def build_embedder(settings: Settings) -> EmbeddingProvider:
    if settings.provider == "fake":
        from kb.providers.fake import FakeEmbeddingProvider

        return FakeEmbeddingProvider()
    from kb.providers.bedrock import BedrockEmbeddingProvider

    return BedrockEmbeddingProvider(settings.embedding_model_id)


def build_chat(settings: Settings) -> ChatProvider:
    if settings.provider == "fake":
        from kb.providers.fake import FakeChatProvider

        return FakeChatProvider()
    from kb.providers.bedrock import BedrockChatProvider

    return BedrockChatProvider(settings.chat_model_id)


def build_reranker(settings: Settings) -> RerankProvider | None:
    """Cohere Rerank on Bedrock; the fake provider has none, so the fused order is kept."""
    if settings.provider == "fake":
        return None
    from kb.providers.bedrock import BedrockRerankProvider

    return BedrockRerankProvider(settings.rerank_model_id)


def build_sync(
    database: Database, settings: Settings
) -> tuple[DirectorySyncService, ContentSyncService]:
    embedder = _checked_embedder(database, settings)
    repos = database.repositories()
    directory = DirectorySyncService(
        DirectoryConnector(settings.sources_dir / "directory" / "employees.json"),
        repos.principals,
        repos.sync_states,
    )
    content = ContentSyncService(
        PolicyConnector(settings.sources_dir / "policies"),
        repos.items,
        repos.sync_states,
        embedder,
    )
    return directory, content


def build_retrieval(database: Database, settings: Settings) -> RetrievalService:
    embedder = _checked_embedder(database, settings)
    repos = database.repositories()
    return RetrievalService(
        AuthorizationService(repos.principals, repos.items),
        repos.items,
        repos.sync_states,
        database.chunk_search(),
        embedder,
        reranker=build_reranker(settings),
        freshness_slo_seconds=settings.freshness_slo_seconds,
    )


def _checked_embedder(database: Database, settings: Settings) -> EmbeddingProvider:
    """The configured embedder, refused if its vectors do not fit the chunks table."""
    embedder = build_embedder(settings)
    database.check_embedding_dimension(embedder.dimension)
    return embedder
