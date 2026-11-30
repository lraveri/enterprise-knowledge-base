import pytest
from support.scenarios import TODAY, edit_directory, edit_policy, groups_of

from kb.storage.database import Repositories
from kb.storage.search import ChunkFilter

pytestmark = pytest.mark.integration

SALARY = "policies:policy:salary-bands"
REMOTE = "policies:policy:remote-work"
GIULIA = "giulia.rossi@example.com"


def visible(repos: Repositories, index, email: str, query: str) -> set[str]:
    principals = repos.principals.principals_for(email)
    hits = index.search_lexical(query, ChunkFilter(principals, TODAY), 20)
    return {hit.item_id for hit in hits}


def chunk_ids(index, query: str = "policy", principals=("group:all-employees",)) -> set[str]:
    hits = index.search_lexical(query, ChunkFilter(list(principals), TODAY, True), 1000)
    return {hit.chunk_id for hit in hits}


def test_first_cycle_stores_the_whole_corpus(synced, repos: Repositories) -> None:
    _engine, _embedder, _index, sources = synced
    policy_count = len(list((sources / "policies").glob("*.md")))
    assert len(repos.items.content_hashes("policies")) == policy_count
    assert all(repos.items.chunk_count(item.item_id) for item in repos.items.all())
    assert set(repos.sync_states.all()) == {"directory", "policies"}


def test_second_cycle_without_changes_does_nothing(synced, repos: Repositories) -> None:
    engine, embedder, _index, _ = synced
    before = (embedder.embedded_texts, repos.items.chunk_count())
    report = engine.run_cycle()
    assert report.policies.unchanged == report.policies.items_seen
    assert (embedder.embedded_texts, repos.items.chunk_count()) == before


def test_ac05_membership_change_needs_no_chunk_writes(synced, repos: Repositories) -> None:
    engine, embedder, index, sources = synced
    assert SALARY not in visible(repos, index, GIULIA, "salary bands")
    before = (embedder.embedded_texts, chunk_ids(index))

    edit_directory(sources, GIULIA, groups=[*groups_of(sources, GIULIA), "people-team"])
    engine.run_cycle()
    assert SALARY in visible(repos, index, GIULIA, "salary bands")

    edit_directory(
        sources, GIULIA, groups=[g for g in groups_of(sources, GIULIA) if g != "people-team"]
    )
    engine.run_cycle()
    assert SALARY not in visible(repos, index, GIULIA, "salary bands")
    assert (embedder.embedded_texts, chunk_ids(index)) == before


def test_ac06_body_edit_reembeds_only_that_policy(synced, repos: Repositories) -> None:
    engine, embedder, index, sources = synced
    before_texts = embedder.embedded_texts
    edit_policy(sources, "remote-work", "up to 30 working days", "up to 40 working days")
    report = engine.run_cycle()
    assert report.policies.updated == 1
    assert report.policies.reembedded == 1
    assert embedder.embedded_texts - before_texts == repos.items.chunk_count(REMOTE)
    assert repos.items.get(REMOTE).content_version == 2
    hits = index.search_lexical(
        "40 working days", ChunkFilter(repos.principals.principals_for(GIULIA), TODAY), 5
    )
    assert any("40 working days" in hit.text for hit in hits)
    assert not any("30 working days" in hit.text for hit in hits if hit.item_id == REMOTE)


def test_ac07_acl_only_change_applies_without_reembedding(synced, repos: Repositories) -> None:
    engine, embedder, index, sources = synced
    before_texts = embedder.embedded_texts
    before_chunks = chunk_ids(index, "salary", ["group:people-team"])
    edit_policy(
        sources,
        "salary-bands",
        "allowed_groups: [people-team]",
        "allowed_groups: [people-team, engineering]",
    )
    report = engine.run_cycle()
    assert report.policies.metadata_updates == 1 and report.policies.reembedded == 0
    assert embedder.embedded_texts == before_texts
    assert chunk_ids(index, "salary", ["group:people-team"]) == before_chunks
    assert SALARY in visible(repos, index, GIULIA, "salary bands")


def test_ac08_deleted_policy_disappears_with_its_chunks(synced, repos: Repositories) -> None:
    engine, _, index, sources = synced
    (sources / "policies" / "remote-work.md").unlink()
    report = engine.run_cycle()
    assert report.policies.deleted == 1
    assert repos.items.get(REMOTE) is None
    assert repos.items.raw_version_count(REMOTE) == 0
    assert repos.items.chunk_count(REMOTE) == 0
    assert REMOTE not in visible(repos, index, GIULIA, "work from abroad")


def test_ac12_malformed_policy_keeps_the_previous_version(synced, repos: Repositories) -> None:
    engine, _, index, sources = synced
    (sources / "policies" / "remote-work.md").write_text("---\nid: remote-work\nbroken: [\n")
    report = engine.run_cycle()
    assert report.policies.errors and report.policies.errors[0]["item_id"] == REMOTE
    assert report.policies.deleted == 0
    assert repos.items.get(REMOTE).version == 1
    assert REMOTE in visible(repos, index, GIULIA, "work from abroad")
    assert repos.sync_states.all()["policies"].errors[0]["item_id"] == REMOTE


def test_unreadable_directory_deactivates_nobody(synced, repos: Repositories) -> None:
    engine, _, _, sources = synced
    (sources / "directory" / "employees.json").write_text("{broken")
    report = engine.run_cycle()
    assert report.directory.available is False
    assert repos.principals.principals_for(GIULIA)


def test_removed_employee_loses_access(synced, repos: Repositories) -> None:
    engine, _, index, sources = synced
    edit_directory(sources, GIULIA, active=False)
    engine.run_cycle()
    assert repos.principals.principals_for(GIULIA) == []
    assert visible(repos, index, GIULIA, "parental leave") == set()


def test_ac19_embedding_failure_keeps_the_previous_version_served(
    synced, repos: Repositories
) -> None:
    engine, embedder, index, sources = synced
    edit_policy(sources, "remote-work", "up to 30 working days", "up to 40 working days")
    embedder.failures = 1
    report = engine.run_cycle()
    assert any(error["item_id"] == REMOTE for error in report.policies.errors)
    assert repos.items.get(REMOTE).version == 1
    assert REMOTE in visible(repos, index, GIULIA, "30 working days")

    report = engine.run_cycle()
    assert report.policies.errors == []
    assert repos.items.get(REMOTE).content_version == 2
    hits = index.search_lexical(
        "working days", ChunkFilter(repos.principals.principals_for(GIULIA), TODAY), 20
    )
    assert any("40 working days" in hit.text for hit in hits if hit.item_id == REMOTE)


def test_ac20_reembed_rebuilds_the_same_chunks_from_postgres(synced, repos: Repositories) -> None:
    engine, _, index, _ = synced
    query = ChunkFilter(repos.principals.principals_for(GIULIA), TODAY)
    results_before = [hit.chunk_id for hit in index.search_lexical("parental leave", query, 10)]
    count = repos.items.chunk_count()
    report = engine.reembed()
    assert report.errors == [] and report.reembedded == len(repos.items.all())
    assert repos.items.chunk_count() == count
    assert [
        hit.chunk_id for hit in index.search_lexical("parental leave", query, 10)
    ] == results_before


def test_superseded_flags_follow_effective_dates(synced, repos: Repositories) -> None:
    _engine, _, index, _ = synced
    filters = ChunkFilter(repos.principals.principals_for(GIULIA), TODAY)
    ids = {
        hit.item_id for hit in index.search_lexical("meal allowance business trips", filters, 20)
    }
    assert "policies:policy:travel-expenses" in ids
    assert "policies:policy:travel-expenses-2025" not in ids
    ids = {hit.item_id for hit in index.search_lexical("work from abroad", filters, 20)}
    assert REMOTE in ids and "policies:policy:remote-work-2027" not in ids
