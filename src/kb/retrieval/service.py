"""Permission-aware retrieval (system-design.md §6.3, poc-spec.md §7.3).

The caller is resolved by the authorization service at every call, and the chunk search applies
the caller's current principals inside the SQL query. Chunks, ACLs and items live in one database
and are written in one transaction, so a revoked permission or a deleted item is never served
and no separate post-check is needed. Candidates are then ranked by `ranking`.
"""

import logging
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from typing import Any

from kb.authorization.service import AuthorizationService
from kb.models import Employee, ItemId, StoredItem
from kb.providers.protocols import EmbeddingProvider, RerankProvider
from kb.retrieval.models import Evidence, SearchResult, SourceStatus
from kb.retrieval.ranking import Candidate, applies_to, rank, reciprocal_rank_fusion
from kb.storage.repositories import ItemRepository, SyncStateRepository
from kb.storage.search import ChunkHit, ChunkSearch

logger = logging.getLogger(__name__)

CANDIDATES_PER_QUERY = 20


def source_statuses(
    sync_states: SyncStateRepository, *, freshness_slo: timedelta, now: datetime
) -> dict[str, SourceStatus]:
    """Freshness of every source: its last completed sync, and whether it is within the SLO."""
    return {
        source: SourceStatus(
            source=source,
            last_completed_at=state.last_completed_at,
            within_slo=state.last_completed_at is not None
            and now - state.last_completed_at <= freshness_slo,
            items_seen=state.items_seen,
            errors=state.errors,
        )
        for source, state in sync_states.all().items()
    }


class RetrievalService:
    def __init__(
        self,
        authorization: AuthorizationService,
        items: ItemRepository,
        sync_states: SyncStateRepository,
        search: ChunkSearch,
        embedder: EmbeddingProvider,
        *,
        reranker: RerankProvider | None = None,
        freshness_slo_seconds: int,
        today: Callable[[], date] = date.today,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self.authorization = authorization
        self.items = items
        self.sync_states = sync_states
        self.chunk_search = search
        self.embedder = embedder
        self.reranker = reranker
        self.freshness_slo = timedelta(seconds=freshness_slo_seconds)
        self.today = today
        self.now = now

    def search(
        self, user_email: str, query: str, *, include_history: bool = False, top_k: int = 5
    ) -> SearchResult:
        caller = self.authorization.caller(user_email)
        if caller is None or not query.strip():
            return SearchResult(user_known=caller is not None)
        chunk_filter = self.authorization.chunk_filter(
            caller, today=self.today(), include_history=include_history
        )
        lexical = self.chunk_search.search_lexical(query, chunk_filter, CANDIDATES_PER_QUERY)
        vector = self.chunk_search.search_vector(
            self.embedder.embed_query(query), chunk_filter, CANDIDATES_PER_QUERY
        )
        ranked = rank(query, self._candidates(lexical, vector), caller, self.reranker)

        statuses = self.source_status()
        evidence = [
            self._evidence(hit=hit, item=item, score=score, caller=caller, statuses=statuses)
            for score, hit, item in ranked[:top_k]
        ]
        logger.info(
            "search served",
            extra={
                "candidates": len(ranked),
                "returned": len(evidence),
                "stale": sum(e.stale for e in evidence),
            },
        )
        return SearchResult(evidence=evidence)

    def get_policy(
        self, user_email: str, item_id: ItemId, *, section: str | None = None
    ) -> dict[str, Any] | None:
        caller = self.authorization.caller(user_email)
        if caller is None or not self.authorization.can_read(caller, item_id):
            return None
        item = self.items.get(item_id)
        if item is None:
            return None
        sections = [s for s in item.sections if section is None or section in s.path]
        if section is not None and not sections:
            return None
        status = self.source_status().get(item.source)
        return {
            "item_id": item.item_id,
            "title": item.title,
            "source_path": item.source_path,
            "version": item.version,
            "language": item.language,
            "countries": item.countries,
            "employment_types": item.employment_types,
            "effective_from": item.effective_from.isoformat(),
            "effective_to": item.effective_to.isoformat() if item.effective_to else None,
            "applies_to_user": applies_to(item, caller),
            "synced_at": (
                status.last_completed_at if status and status.last_completed_at else item.synced_at
            ).isoformat(),
            "stale": not status.within_slo if status else True,
            "sections": [{"section_path": s.path, "text": s.text} for s in sections],
        }

    def source_status(self) -> dict[str, SourceStatus]:
        return source_statuses(self.sync_states, freshness_slo=self.freshness_slo, now=self.now())

    def _candidates(self, lexical: list[ChunkHit], vector: list[ChunkHit]) -> list[Candidate]:
        """Fused candidates, best first, with their items; hits of vanished items are dropped."""
        hits = {hit.chunk_id: hit for hit in lexical + vector}
        scores = reciprocal_rank_fusion(lexical, vector)
        items = self.items.get_many(sorted({hit.item_id for hit in hits.values()}))
        return [
            (score, hits[chunk_id], items[hits[chunk_id].item_id])
            for chunk_id, score in sorted(scores.items(), key=lambda pair: pair[1], reverse=True)
            if hits[chunk_id].item_id in items
        ]

    def _evidence(
        self,
        *,
        hit: ChunkHit,
        item: StoredItem,
        score: float,
        caller: Employee,
        statuses: dict[str, SourceStatus],
    ) -> Evidence:
        status = statuses.get(item.source)
        return Evidence(
            item_id=item.item_id,
            title=item.title,
            section_path=hit.section_path,
            text=hit.text,
            source_path=item.source_path,
            version=item.version,
            effective_from=item.effective_from,
            effective_to=item.effective_to,
            applies_to_user=applies_to(item, caller),
            synced_at=status.last_completed_at
            if status and status.last_completed_at
            else item.synced_at,
            stale=not status.within_slo if status else True,
            flags=hit.flags,
            score=round(score, 6),
        )
