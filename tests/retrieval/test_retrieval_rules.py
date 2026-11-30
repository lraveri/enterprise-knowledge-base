"""RetrievalService rules on a small corpus in PostgreSQL: authorization, ranking, freshness."""

from datetime import UTC, date, datetime, timedelta

import pytest
from support.builders import make_retrieval

from kb.errors import ProviderError
from kb.ingestion.pipeline import chunk_item, embed_chunks
from kb.models import (
    Employee,
    ItemId,
    KnowledgeItem,
    PrincipalId,
    Section,
    StoredItem,
    group_principal,
    policy_item_id,
)
from kb.providers.fake import FakeEmbeddingProvider
from kb.retrieval.service import RetrievalService
from kb.storage.database import Repositories
from kb.storage.search import ChunkSearch

pytestmark = pytest.mark.integration

TODAY = date(2026, 11, 27)
ITALIAN = "giulia@example.com"
CANADIAN = "emma@example.com"
EMBEDDER = FakeEmbeddingProvider()


def employee(email: str, country: str, groups: list[str]) -> Employee:
    return Employee(
        email=email,
        name=email,
        country=country,
        employment_type="employee",
        department="engineering",
        groups=groups,
    )


def policy(slug: str, text: str, countries: list[str], groups: list[str]) -> KnowledgeItem:
    return KnowledgeItem(
        item_id=policy_item_id(slug),
        source="policies",
        source_path=f"{slug}.md",
        title=slug,
        language="en",
        owner="people",
        countries=countries,
        employment_types=["employee"],
        effective_from=date(2026, 1, 1),
        effective_to=None,
        supersedes=None,
        system_of_record=True,
        acl=[group_principal(group) for group in groups],
        sections=[Section(path=["Rules"], text=text)],
        content_hash=text,
        body_hash=text,
    )


class Fixture:
    def __init__(self, repos: Repositories, search: ChunkSearch) -> None:
        self.repos = repos
        self.search = search
        self.repos.principals.replace_directory(
            [
                employee(ITALIAN, "IT", ["all-employees"]),
                employee(CANADIAN, "CA", ["all-employees"]),
            ]
        )
        for item in [
            policy("leave-it", "parental leave lasts 20 weeks", ["IT"], ["all-employees"]),
            policy("leave-ca", "parental leave lasts 18 weeks", ["CA"], ["all-employees"]),
            policy("salary", "salary bands and parental leave pay", ["GLOBAL"], ["people-team"]),
        ]:
            self.add(item)
        for source in ("policies", "directory"):
            self.repos.sync_states.start(source)
            self.repos.sync_states.complete(source, counts={}, errors=[])

    def add(self, item: KnowledgeItem) -> StoredItem:
        chunks = embed_chunks(chunk_item(item, 1), EMBEDDER)
        self.repos.items.upsert(item, raw=item.content_hash, chunks=chunks)
        stored = self.repos.items.get(item.item_id)
        assert stored is not None
        return stored

    def retriever(self, *, hours_later: int = 0, reranker=None) -> RetrievalService:
        return make_retrieval(
            self.repos,
            self.search,
            EMBEDDER,
            reranker=reranker,
            freshness_slo_seconds=900,
            today=lambda: TODAY,
            now=lambda: datetime.now(UTC) + timedelta(hours=hours_later),
        )


@pytest.fixture
def fixture(repos: Repositories, chunk_search: ChunkSearch) -> Fixture:
    return Fixture(repos, chunk_search)


def test_applicable_policy_ranks_first(fixture: Fixture) -> None:
    italian = fixture.retriever().search(ITALIAN, "parental leave weeks").evidence
    canadian = fixture.retriever().search(CANADIAN, "parental leave weeks").evidence
    assert italian[0].item_id == policy_item_id("leave-it") and italian[0].applies_to_user
    assert canadian[0].item_id == policy_item_id("leave-ca") and canadian[0].applies_to_user


def test_restricted_policy_is_never_returned(fixture: Fixture) -> None:
    result = fixture.retriever().search(ITALIAN, "salary bands")
    assert policy_item_id("salary") not in {e.item_id for e in result.evidence}


def test_acl_change_applies_to_the_next_search(fixture: Fixture) -> None:
    item_id = policy_item_id("leave-it")
    stored = fixture.repos.items.get(item_id)
    assert stored is not None
    fixture.repos.items.upsert(
        stored.model_copy(update={"acl": [PrincipalId("group:managers")], "content_hash": "x"}),
        raw="x",
        chunks=None,
    )
    result = fixture.retriever().search(ITALIAN, "parental leave weeks")
    assert item_id not in {e.item_id for e in result.evidence}


def test_deleted_item_is_not_served(fixture: Fixture) -> None:
    fixture.repos.items.delete(policy_item_id("leave-it"))
    result = fixture.retriever().search(ITALIAN, "parental leave weeks")
    assert policy_item_id("leave-it") not in {e.item_id for e in result.evidence}


def test_unknown_or_inactive_user_gets_nothing(fixture: Fixture) -> None:
    result = fixture.retriever().search("nobody@example.com", "parental leave")
    assert result.evidence == [] and result.user_known is False
    fixture.repos.principals.replace_directory([employee(CANADIAN, "CA", ["all-employees"])])
    assert fixture.retriever().search(ITALIAN, "parental leave").evidence == []


def test_evidence_is_stale_once_the_slo_is_exceeded(fixture: Fixture) -> None:
    assert not any(e.stale for e in fixture.retriever().search(ITALIAN, "parental").evidence)
    assert all(
        e.stale for e in fixture.retriever(hours_later=2).search(ITALIAN, "parental").evidence
    )


def test_get_policy_hides_missing_and_forbidden_alike(fixture: Fixture) -> None:
    retriever = fixture.retriever()
    assert retriever.get_policy(ITALIAN, policy_item_id("salary")) is None
    assert retriever.get_policy(ITALIAN, ItemId("policies:policy:missing")) is None
    policy_view = retriever.get_policy(ITALIAN, policy_item_id("leave-it"), section="Rules")
    assert policy_view is not None and policy_view["applies_to_user"] is True
    assert retriever.get_policy(ITALIAN, policy_item_id("leave-it"), section="Nope") is None


def test_source_status_follows_the_sync_state(fixture: Fixture) -> None:
    fixture.repos.sync_states.start("tickets")
    status = fixture.retriever().source_status()
    assert status["policies"].within_slo and not status["tickets"].within_slo


class KeywordReranker:
    """Scores a document 1.0 if it contains the keyword, else 0.1."""

    model_id = "keyword"

    def __init__(self, keyword: str, *, fail: bool = False) -> None:
        self.keyword = keyword
        self.fail = fail
        self.documents: list[str] = []

    def rerank(self, query: str, documents: list[str]) -> list[float]:
        if self.fail:
            raise ProviderError("simulated rerank failure")
        self.documents = documents
        return [1.0 if self.keyword in document else 0.1 for document in documents]


def test_reranker_scores_decide_the_order(fixture: Fixture) -> None:
    reranker = KeywordReranker("18 weeks")
    evidence = fixture.retriever(reranker=reranker).search(ITALIAN, "parental leave weeks").evidence
    assert evidence[0].item_id == policy_item_id("leave-ca")
    assert all(document.startswith(("leave-", "salary")) for document in reranker.documents)


def test_applicability_boost_applies_to_reranker_scores(fixture: Fixture) -> None:
    reranker = KeywordReranker("parental leave lasts")
    evidence = fixture.retriever(reranker=reranker).search(ITALIAN, "parental leave weeks").evidence
    assert evidence[0].item_id == policy_item_id("leave-it")


def test_rerank_failure_keeps_the_fused_order(fixture: Fixture) -> None:
    failing = fixture.retriever(reranker=KeywordReranker("x", fail=True))
    expected = fixture.retriever().search(ITALIAN, "parental leave weeks").evidence
    assert failing.search(ITALIAN, "parental leave weeks").evidence == expected
