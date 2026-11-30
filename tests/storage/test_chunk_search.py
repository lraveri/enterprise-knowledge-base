"""PostgreSQL chunk search and chunk storage: filters, full-text, vectors and cascades."""

from datetime import date

import pytest

from kb.errors import StoreError
from kb.ingestion.pipeline import chunk_item, embed_chunks
from kb.models import KnowledgeItem, Section
from kb.providers.fake import FakeEmbeddingProvider
from kb.storage.database import Database, Repositories
from kb.storage.search import ChunkFilter, ChunkSearch

pytestmark = pytest.mark.integration

TODAY = date(2026, 11, 27)
EMBEDDER = FakeEmbeddingProvider()
EVERYONE = ["group:all-employees"]


def item(slug: str, text: str, **overrides) -> KnowledgeItem:
    values = {
        "item_id": f"policies:policy:{slug}",
        "source": "policies",
        "source_path": f"{slug}.md",
        "title": slug.replace("-", " ").title(),
        "language": "en",
        "owner": "people",
        "countries": ["GLOBAL"],
        "employment_types": ["employee"],
        "effective_from": date(2026, 1, 1),
        "effective_to": None,
        "supersedes": None,
        "system_of_record": True,
        "acl": EVERYONE,
        "sections": [Section(path=["Rules"], text=text)],
        "content_hash": text,
        "body_hash": text,
    }
    return KnowledgeItem(**(values | overrides))


def put(repos: Repositories, slug: str, text: str, **overrides) -> KnowledgeItem:
    new = item(slug, text, **overrides)
    stored = repos.items.get(new.item_id)
    version = 1 if stored is None else stored.content_version + 1
    chunks = embed_chunks(chunk_item(new, version), EMBEDDER)
    repos.items.upsert(new, raw=text, chunks=chunks)
    return new


def lexical_ids(
    search: ChunkSearch, query: str, principals: list[str], include_history: bool = False
) -> set[str]:
    filters = ChunkFilter(principals, TODAY, include_history)
    return {hit.item_id for hit in search.search_lexical(query, filters, 10)}


def vector_ids(search: ChunkSearch, query: str, principals: list[str]) -> set[str]:
    filters = ChunkFilter(principals, TODAY)
    return {hit.item_id for hit in search.search_vector(EMBEDDER.embed_query(query), filters, 10)}


def test_both_queries_filter_by_principals(repos: Repositories, chunk_search: ChunkSearch) -> None:
    put(repos, "travel", "Meal allowance is 45 euros per day.")
    put(repos, "salary", "Salary bands for engineers.", acl=["group:people-team"])
    employee = ["user:a@example.com", "group:all-employees"]
    people = ["user:p@example.com", "group:people-team"]
    assert lexical_ids(chunk_search, "salary bands", employee) == set()
    assert vector_ids(chunk_search, "salary bands", employee) == {"policies:policy:travel"}
    assert lexical_ids(chunk_search, "salary bands", people) == {"policies:policy:salary"}
    assert vector_ids(chunk_search, "salary bands", people) == {"policies:policy:salary"}


def test_acl_change_applies_without_rewriting_chunks(
    repos: Repositories, chunk_search: ChunkSearch
) -> None:
    salary = put(repos, "salary", "Salary bands for engineers.", acl=["group:people-team"])
    chunk_ids = {
        hit.chunk_id
        for hit in chunk_search.search_lexical(
            "salary", ChunkFilter(["group:people-team"], TODAY), 10
        )
    }
    repos.items.upsert(
        salary.model_copy(update={"acl": ["group:managers"], "content_hash": "x"}),
        raw="x",
        chunks=None,
    )
    hits = chunk_search.search_lexical("salary", ChunkFilter(["group:managers"], TODAY), 10)
    assert {hit.chunk_id for hit in hits} == chunk_ids
    assert lexical_ids(chunk_search, "salary", ["group:people-team"]) == set()


def test_validity_filter_hides_expired_future_and_superseded(
    repos: Repositories, chunk_search: ChunkSearch
) -> None:
    put(repos, "replaced", "Vacation is 10 days.")
    put(repos, "current", "Vacation is 20 days.", supersedes="policies:policy:replaced")
    put(
        repos,
        "expired",
        "Vacation is 15 days.",
        effective_to=date(2025, 12, 31),
        effective_from=date(2025, 1, 1),
    )
    put(repos, "future", "Vacation is 25 days.", effective_from=date(2027, 1, 1))
    assert lexical_ids(chunk_search, "vacation days", EVERYONE) == {"policies:policy:current"}
    assert lexical_ids(chunk_search, "vacation days", EVERYONE, include_history=True) == {
        "policies:policy:current",
        "policies:policy:expired",
        "policies:policy:future",
        "policies:policy:replaced",
    }


def test_a_more_restricted_successor_does_not_hide_the_old_version(
    repos: Repositories, chunk_search: ChunkSearch
) -> None:
    put(repos, "old", "Vacation is 15 days.")
    put(
        repos,
        "new",
        "Vacation is 20 days.",
        supersedes="policies:policy:old",
        acl=["group:managers"],
    )
    assert lexical_ids(chunk_search, "vacation", EVERYONE) == {"policies:policy:old"}


def test_italian_text_is_stemmed_with_the_italian_configuration(
    repos: Repositories, chunk_search: ChunkSearch
) -> None:
    put(
        repos, "ferie", "I dipendenti hanno diritto a 26 giorni di ferie retribuite.", language="it"
    )
    assert lexical_ids(chunk_search, "retribuita", EVERYONE) == {"policies:policy:ferie"}


def test_any_query_word_matches_and_more_words_rank_higher(
    repos: Repositories, chunk_search: ChunkSearch
) -> None:
    put(repos, "travel", "Meal allowance on business trips is 45 euros.")
    put(repos, "equipment", "The allowance for home office equipment is 300 euros.")
    hits = chunk_search.search_lexical(
        "meal allowance business trips", ChunkFilter(EVERYONE, TODAY), 10
    )
    assert [hit.item_id for hit in hits] == ["policies:policy:travel", "policies:policy:equipment"]


def test_content_change_replaces_the_chunks_in_the_same_transaction(
    repos: Repositories, chunk_search: ChunkSearch
) -> None:
    put(repos, "travel", "Meal allowance is 45 euros.")
    put(repos, "travel", "Meal allowance is 50 euros.")
    hits = chunk_search.search_lexical("meal allowance", ChunkFilter(EVERYONE, TODAY), 10)
    assert [hit.text for hit in hits] == ["Meal allowance is 50 euros."]
    assert all("#2#" in hit.chunk_id for hit in hits)


def test_content_change_without_chunks_is_refused(repos: Repositories) -> None:
    travel = put(repos, "travel", "Meal allowance is 45 euros.")
    changed = travel.model_copy(update={"content_hash": "v2", "body_hash": "v2"})
    with pytest.raises(StoreError, match="no chunks"):
        repos.items.upsert(changed, raw="v2", chunks=None)
    assert repos.items.get(travel.item_id).version == 1


def test_deleting_an_item_deletes_its_chunks(repos: Repositories) -> None:
    travel = put(repos, "travel", "Meal allowance is 45 euros.")
    assert repos.items.chunk_count(travel.item_id) == 1
    assert repos.items.delete(travel.item_id)
    assert repos.items.chunk_count() == 0


def test_empty_principals_match_nothing(repos: Repositories, chunk_search: ChunkSearch) -> None:
    put(repos, "travel", "Meal allowance is 45 euros.")
    assert lexical_ids(chunk_search, "meal allowance", []) == set()
    assert vector_ids(chunk_search, "meal allowance", []) == set()


def test_a_provider_with_another_dimension_is_refused(database: Database) -> None:
    with pytest.raises(StoreError, match="dimension"):
        database.check_embedding_dimension(EMBEDDER.dimension + 1)
