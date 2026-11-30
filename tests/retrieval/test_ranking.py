"""Rank fusion, reranking and the applicability boost, on hand-made candidates."""

from datetime import UTC, date, datetime

from kb.errors import ProviderError
from kb.models import Employee, ItemId, Section, StoredItem, group_principal
from kb.retrieval.ranking import APPLICABILITY_BOOST, rank, reciprocal_rank_fusion
from kb.storage.search import ChunkHit

ITALIAN = Employee(
    email="giulia@example.com",
    name="Giulia",
    country="IT",
    employment_type="employee",
    department="engineering",
)


def hit(chunk_id: str) -> ChunkHit:
    return ChunkHit(chunk_id, ItemId(chunk_id), 1.0, ["s"], f"text of {chunk_id}")


def item(item_id: str, countries: list[str]) -> StoredItem:
    return StoredItem(
        item_id=ItemId(item_id),
        source="policies",
        source_path=f"{item_id}.md",
        title=item_id,
        language="en",
        owner="people",
        countries=countries,
        employment_types=["employee"],
        effective_from=date(2026, 1, 1),
        effective_to=None,
        supersedes=None,
        system_of_record=True,
        acl=[group_principal("all-employees")],
        sections=[Section(path=["s"], text="t")],
        content_hash="h",
        body_hash="h",
        version=1,
        content_version=1,
        synced_at=datetime(2026, 11, 27, tzinfo=UTC),
    )


class FixedReranker:
    model_id = "fixed"

    def __init__(self, scores: list[float] | None) -> None:
        self.scores = scores

    def rerank(self, query: str, documents: list[str]) -> list[float]:
        if self.scores is None:
            raise ProviderError("simulated rerank failure")
        return self.scores


def test_reciprocal_rank_fusion_rewards_agreement() -> None:
    scores = reciprocal_rank_fusion([hit("a"), hit("b")], [hit("b"), hit("c")])
    assert max(scores, key=scores.__getitem__) == "b"


def test_reranker_scores_replace_the_fused_order() -> None:
    candidates = [(0.9, hit("a"), item("a", ["US"])), (0.1, hit("b"), item("b", ["US"]))]
    ranked = rank("q", candidates, ITALIAN, FixedReranker([0.2, 0.8]))
    assert [entry[1].chunk_id for entry in ranked] == ["b", "a"]


def test_applicable_items_are_boosted_not_dropped() -> None:
    candidates = [(0.9, hit("us"), item("us", ["US"])), (0.7, hit("it"), item("it", ["IT"]))]
    ranked = rank("q", candidates, ITALIAN, None)
    assert [entry[1].chunk_id for entry in ranked] == ["it", "us"]
    assert ranked[0][0] == 0.7 * APPLICABILITY_BOOST


def test_rerank_failure_keeps_the_fused_scores() -> None:
    candidates = [(0.9, hit("a"), item("a", ["US"])), (0.1, hit("b"), item("b", ["US"]))]
    ranked = rank("q", candidates, ITALIAN, FixedReranker(None))
    assert [(entry[0], entry[1].chunk_id) for entry in ranked] == [(0.9, "a"), (0.1, "b")]
