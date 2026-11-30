"""Ranking of search candidates: rank fusion, reranking and the applicability boost.

Fusion combines the keyword and vector rankings, the reranker reads query and passage together,
and policies that apply to the caller are boosted but never dropped (poc-spec.md §7.3).
"""

import logging

from kb.errors import ProviderError
from kb.models import GLOBAL, Employee, StoredItem
from kb.providers.protocols import RerankProvider
from kb.storage.search import ChunkHit

logger = logging.getLogger(__name__)

RRF_K = 60
APPLICABILITY_BOOST = 1.5

type Candidate = tuple[float, ChunkHit, StoredItem]


def applies_to(item: StoredItem, employee: Employee) -> bool:
    country_matches = GLOBAL in item.countries or employee.country in item.countries
    return country_matches and employee.employment_type in item.employment_types


def reciprocal_rank_fusion(*rankings: list[ChunkHit]) -> dict[str, float]:
    scores: dict[str, float] = {}
    for ranking in rankings:
        for rank, hit in enumerate(ranking, start=1):
            scores[hit.chunk_id] = scores.get(hit.chunk_id, 0.0) + 1.0 / (RRF_K + rank)
    return scores


def rank(
    query: str,
    candidates: list[Candidate],
    caller: Employee,
    reranker: RerankProvider | None,
) -> list[Candidate]:
    """Orders fused candidates by reranker score, or fused score, times the applicability boost."""
    relevance = _relevance(query, candidates, reranker)
    ranked = [
        (score * (APPLICABILITY_BOOST if applies_to(item, caller) else 1.0), hit, item)
        for score, (_, hit, item) in zip(relevance, candidates, strict=True)
    ]
    ranked.sort(key=lambda entry: entry[0], reverse=True)
    return ranked


def _relevance(
    query: str, candidates: list[Candidate], reranker: RerankProvider | None
) -> list[float]:
    """Reranker scores when a reranker is set and answers, otherwise the fused scores."""
    fused = [score for score, _, _ in candidates]
    if reranker is None or not candidates:
        return fused
    documents = [
        f"{item.title} › {' › '.join(hit.section_path)}\n\n{hit.text}"
        for _, hit, item in candidates
    ]
    try:
        return reranker.rerank(query, documents)
    except ProviderError as error:
        logger.warning("reranking failed, keeping the fused order", extra={"error": str(error)})
        return fused
