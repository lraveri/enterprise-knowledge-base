from pathlib import Path

from kb.errors import ProviderError
from kb.providers.fake import FakeEmbeddingProvider
from kb.storage.database import Repositories
from support.builders import Sync, make_sync
from support.sources import TODAY, copy_sources, edit_directory, edit_policy, groups_of

__all__ = [
    "TODAY",
    "FlakyEmbedder",
    "copy_sources",
    "edit_directory",
    "edit_policy",
    "groups_of",
    "make_engine",
]


class FlakyEmbedder(FakeEmbeddingProvider):
    def __init__(self) -> None:
        super().__init__()
        self.failures = 0

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if self.failures:
            self.failures -= 1
            raise ProviderError("simulated Bedrock failure")
        return super().embed_documents(texts)


def make_engine(repos: Repositories, sources: Path) -> tuple[Sync, FlakyEmbedder]:
    embedder = FlakyEmbedder()
    return make_sync(repos, embedder, sources), embedder
