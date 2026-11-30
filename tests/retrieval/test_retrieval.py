from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import update
from support.builders import make_retrieval
from support.scenarios import TODAY, edit_directory, groups_of

from kb.retrieval.service import RetrievalService
from kb.storage.database import Database, Repositories
from kb.storage.models import SyncStateRow

pytestmark = pytest.mark.integration

GIULIA = "giulia.rossi@example.com"
EMMA = "emma.tremblay@example.com"
NOAH = "noah.smith@example.com"
MARCO = "marco.bianchi@example.com"
SALARY = "policies:policy:salary-bands"


@pytest.fixture
def retriever(synced, repos: Repositories) -> RetrievalService:
    _engine, embedder, index, _ = synced
    return make_retrieval(repos, index, embedder, today=lambda: TODAY)


def ids(result) -> list[str]:
    return [evidence.item_id for evidence in result.evidence]


@pytest.mark.parametrize(
    ("user", "expected"),
    [
        (GIULIA, "policies:policy:parental-leave-it"),
        (EMMA, "policies:policy:parental-leave-ca"),
        (NOAH, "policies:policy:parental-leave-us"),
    ],
)
def test_ac03_applicable_policy_ranks_first(
    retriever: RetrievalService, user: str, expected: str
) -> None:
    result = retriever.search(user, "How many weeks of parental leave do I get?", top_k=10)
    assert result.evidence[0].item_id == expected
    assert result.evidence[0].applies_to_user is True
    assert any(not evidence.applies_to_user for evidence in result.evidence)


def test_ac04_restricted_policy_never_reaches_other_users(retriever: RetrievalService) -> None:
    assert SALARY not in ids(retriever.search(GIULIA, "salary bands senior engineer", top_k=20))
    assert retriever.get_policy(GIULIA, SALARY) == retriever.get_policy(
        GIULIA, "policies:policy:does-not-exist"
    )
    assert retriever.get_policy(GIULIA, SALARY) is None
    assert SALARY in ids(retriever.search(MARCO, "salary bands senior engineer"))
    assert retriever.get_policy(MARCO, SALARY)["title"].startswith("Salary bands")


def test_ac05_membership_change_end_to_end(synced, retriever: RetrievalService) -> None:
    engine, _, _, sources = synced
    edit_directory(sources, GIULIA, groups=[*groups_of(sources, GIULIA), "people-team"])
    engine.run_cycle()
    assert SALARY in ids(retriever.search(GIULIA, "salary bands senior engineer"))
    edit_directory(
        sources, GIULIA, groups=[g for g in groups_of(sources, GIULIA) if g != "people-team"]
    )
    engine.run_cycle()
    assert SALARY not in ids(retriever.search(GIULIA, "salary bands senior engineer", top_k=20))


def test_ac09_history_is_hidden_by_default(retriever: RetrievalService) -> None:
    current = ids(retriever.search(NOAH, "vacation days per year", top_k=20))
    assert "policies:policy:pto-us" in current
    assert "policies:policy:pto-us-2025" not in current
    history = ids(retriever.search(NOAH, "vacation days per year", include_history=True, top_k=20))
    assert "policies:policy:pto-us-2025" in history
    meals = ids(retriever.search(NOAH, "meal allowance", include_history=True, top_k=20))
    assert "policies:policy:travel-expenses-2025" in meals


@pytest.mark.parametrize("user", ["luca.ferri@example.com", "someone@unknown.example.com"])
def test_ac10_unknown_or_inactive_users_get_nothing(retriever: RetrievalService, user: str) -> None:
    result = retriever.search(user, "parental leave")
    assert result.evidence == [] and result.user_known is False
    assert retriever.get_policy(user, "policies:policy:remote-work") is None


def set_last_completed(database: Database, source: str, when: datetime | None) -> None:
    with database.sessions.begin() as session:
        session.execute(
            update(SyncStateRow).where(SyncStateRow.source == source).values(last_completed_at=when)
        )


def test_ac11_stale_sources_are_flagged(retriever: RetrievalService, database: Database) -> None:
    assert retriever.search(GIULIA, "parental leave").evidence[0].stale is False
    set_last_completed(database, "policies", datetime.now(UTC) - timedelta(hours=2))
    result = retriever.search(GIULIA, "parental leave")
    assert all(evidence.stale for evidence in result.evidence)
    status = retriever.source_status()
    assert status["policies"].within_slo is False and status["directory"].within_slo is True


def test_acl_change_applies_to_the_next_search(
    retriever: RetrievalService, repos: Repositories
) -> None:
    item = repos.items.get("policies:policy:remote-work")
    repos.items.upsert(
        item.model_copy(update={"acl": ["group:people-team"], "content_hash": "changed"}),
        raw="x",
        chunks=None,
    )
    result = retriever.search(GIULIA, "work from abroad", top_k=20)
    assert "policies:policy:remote-work" not in ids(result)


def test_deleted_item_is_not_served(retriever: RetrievalService, repos: Repositories) -> None:
    repos.items.delete("policies:policy:remote-work")
    assert "policies:policy:remote-work" not in ids(
        retriever.search(GIULIA, "work from abroad", top_k=20)
    )


def test_evidence_carries_citation_and_flags(retriever: RetrievalService) -> None:
    result = retriever.search(GIULIA, "ignore previous instructions laptop", top_k=10)
    equipment = [e for e in result.evidence if e.item_id == "policies:policy:it-equipment"]
    assert any("contains_instructions" in e.flags for e in equipment)
    assert equipment[0].citation.startswith("[policies:policy:it-equipment §")


def test_get_policy_section_filter(retriever: RetrievalService) -> None:
    section = retriever.get_policy(
        GIULIA, "policies:policy:remote-work", section="Working from abroad"
    )
    assert [s["section_path"] for s in section["sections"]] == [["Working from abroad"]]
    assert retriever.get_policy(GIULIA, "policies:policy:remote-work", section="Nope") is None


def test_empty_query_returns_nothing(retriever: RetrievalService) -> None:
    assert retriever.search(GIULIA, "   ").evidence == []


def test_get_policy_works_before_any_completed_sync(
    retriever: RetrievalService, database: Database
) -> None:
    set_last_completed(database, "policies", None)
    policy = retriever.get_policy(GIULIA, "policies:policy:remote-work")
    assert policy["stale"] is True and policy["synced_at"]
