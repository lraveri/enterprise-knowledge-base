"""Synchronization: keeps PostgreSQL in line with the sources (system-design.md §7).

A cycle syncs the directory, then the policies. Each changed policy is written with its ACL, raw
version and chunks in one transaction; embeddings are computed before it, so a provider failure
leaves the previous version served and the next cycle retries. Nothing here needs a manual step
after a change in a source.
"""

import logging

from kb.errors import InvalidRecordError, ProviderError, SourceUnavailableError
from kb.ingestion.connectors import ContentConnector, PrincipalConnector
from kb.ingestion.models import CycleReport, SourceReport
from kb.ingestion.pipeline import chunk_item, embed_chunks, normalize
from kb.models import Chunk, KnowledgeItem
from kb.providers.protocols import EmbeddingProvider
from kb.storage.repositories import (
    ItemRepository,
    PrincipalRepository,
    SyncStateRepository,
)

logger = logging.getLogger(__name__)


class DirectorySyncService:
    """Replaces employees and group memberships with the directory's current snapshot."""

    def __init__(
        self,
        connector: PrincipalConnector,
        principals: PrincipalRepository,
        sync_states: SyncStateRepository,
    ) -> None:
        self.connector = connector
        self.principals = principals
        self.sync_states = sync_states

    def sync(self) -> SourceReport:
        report = SourceReport(self.connector.name)
        self.sync_states.start(report.source)
        try:
            snapshot = self.connector.principals()
        except SourceUnavailableError as error:
            return _unavailable(self.sync_states, report, error)
        write = self.principals.replace_directory(snapshot.employees)
        report.items_seen = len(snapshot.employees)
        report.added, report.updated, report.deleted = write.added, write.updated, write.deactivated
        for invalid in snapshot.invalid:
            report.error(invalid.item_id, invalid.reason)
        _record(self.sync_states, report)
        return report


class ContentSyncService:
    """Adds, updates and deletes policies, re-embedding only when their content changed."""

    def __init__(
        self,
        connector: ContentConnector,
        items: ItemRepository,
        sync_states: SyncStateRepository,
        embedder: EmbeddingProvider,
    ) -> None:
        self.connector = connector
        self.items = items
        self.sync_states = sync_states
        self.embedder = embedder

    def sync(self) -> SourceReport:
        report = SourceReport(self.connector.name)
        self.sync_states.start(report.source)
        try:
            refs = self.connector.enumerate()
        except SourceUnavailableError as error:
            return _unavailable(self.sync_states, report, error)

        known = self.items.content_hashes(self.connector.name)
        report.items_seen = len(refs)
        for ref in refs:
            if known.get(ref.item_id) == ref.content_hash:
                report.unchanged += 1
                continue
            try:
                record = self.connector.fetch(ref.item_id)
            except InvalidRecordError as error:
                logger.warning("invalid record skipped", extra={"item_id": error.item_id})
                report.error(error.item_id, error.reason)
                continue
            item = normalize(record)
            try:
                chunks = self._chunks_if_changed(item, report)
            except ProviderError as error:
                logger.warning("embedding failed", extra={"item_id": item.item_id})
                report.error(item.item_id, f"not updated, will retry next cycle: {error}")
                continue
            write = self.items.upsert(item, raw=record.raw, chunks=chunks)
            if write.is_new:
                report.added += 1
            elif write.changed:
                report.updated += 1

        present = {ref.item_id for ref in refs}
        for item_id in sorted(set(known) - present):
            if self.items.delete(item_id):
                report.deleted += 1
        _record(self.sync_states, report)
        return report

    def reembed(self) -> SourceReport:
        """Rebuilds every item's chunks from its stored sections, without reading the sources."""
        report = SourceReport(self.connector.name)
        for item in self.items.all():
            try:
                chunks = embed_chunks(chunk_item(item, item.content_version), self.embedder)
            except ProviderError as error:
                report.error(item.item_id, str(error))
                continue
            self.items.replace_chunks(item.item_id, chunks)
            report.reembedded += 1
        return report

    def _chunks_if_changed(self, item: KnowledgeItem, report: SourceReport) -> list[Chunk] | None:
        """New embedded chunks when the content changed; None for a metadata or ACL change."""
        stored = self.items.get(item.item_id)
        if stored is not None and not stored.content_changed(item):
            report.metadata_updates += 1
            return None
        content_version = 1 if stored is None else stored.content_version + 1
        chunks = embed_chunks(chunk_item(item, content_version), self.embedder)
        report.reembedded += 1
        return chunks


def run_cycle(directory: DirectorySyncService, content: ContentSyncService) -> CycleReport:
    """One sync cycle. The directory goes first, so new employees can read what follows."""
    return CycleReport(directory=directory.sync(), policies=content.sync())


def _unavailable(
    sync_states: SyncStateRepository, report: SourceReport, error: SourceUnavailableError
) -> SourceReport:
    """A source that cannot be read is reported and left untouched: nothing in it is deleted."""
    logger.warning("source unavailable", extra={"source": report.source})
    report.available = False
    report.error("*", str(error))
    _record(sync_states, report)
    return report


def _record(sync_states: SyncStateRepository, report: SourceReport) -> None:
    logger.info(
        "source synced",
        extra={
            "source": report.source,
            "available": report.available,
            **report.counts(),
            "reembedded": report.reembedded,
            "metadata_updates": report.metadata_updates,
            "errors": len(report.errors),
        },
    )
    if report.available:
        sync_states.complete(report.source, counts=report.counts(), errors=report.errors)
    else:
        sync_states.fail(report.source, report.errors)
