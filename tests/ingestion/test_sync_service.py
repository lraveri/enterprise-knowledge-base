"""Sync services on PostgreSQL: what each kind of change writes, and what it leaves alone."""

from dataclasses import dataclass
from pathlib import Path

import pytest
from support.builders import StoredChunk, Sync, make_sync, stored_chunks
from support.scenarios import FlakyEmbedder
from support.sources import TODAY, copy_sources, edit_directory, edit_policy, groups_of

from kb.models import ItemId, policy_item_id
from kb.storage.database import Database, Repositories
from kb.storage.search import ChunkFilter

pytestmark = pytest.mark.integration

GIULIA = "giulia.rossi@example.com"
REMOTE = policy_item_id("remote-work")
SALARY = policy_item_id("salary-bands")


@dataclass
class Setup:
    engine: Sync
    repos: Repositories
    database: Database
    embedder: FlakyEmbedder
    sources: Path
    chunk_writes: int = 0

    def visible(self, email: str, query: str) -> set[ItemId]:
        principals = self.repos.principals.principals_for(email)
        hits = self.database.chunk_search().search_lexical(
            query, ChunkFilter(principals, TODAY), 50
        )
        return {hit.item_id for hit in hits}

    @property
    def chunks(self) -> dict[ItemId, list[StoredChunk]]:
        return stored_chunks(self.database)

    def content_version_of_chunks(self, item_id: ItemId) -> set[int]:
        return {chunk.content_version for chunk in self.chunks.get(item_id, [])}


@pytest.fixture
def setup(tmp_path: Path, database: Database, repos: Repositories) -> Setup:
    sources = copy_sources(tmp_path)
    embedder = FlakyEmbedder()
    engine = make_sync(repos, embedder, sources)
    setup = Setup(engine, repos, database, embedder, sources)
    upsert, replace = repos.items.upsert, repos.items.replace_chunks

    def counting_upsert(item, *, raw, chunks):  # type: ignore[no-untyped-def]
        setup.chunk_writes += chunks is not None
        return upsert(item, raw=raw, chunks=chunks)

    def counting_replace(item_id, chunks):  # type: ignore[no-untyped-def]
        setup.chunk_writes += 1
        return replace(item_id, chunks)

    repos.items.upsert = counting_upsert  # type: ignore[method-assign]
    repos.items.replace_chunks = counting_replace  # type: ignore[method-assign]
    assert engine.run_cycle().ok
    return setup


def test_first_cycle_stores_chunks_for_every_policy(setup: Setup) -> None:
    policies = set(setup.repos.items.content_hashes("policies"))
    assert policies and set(setup.chunks) == policies


def test_unchanged_sources_cause_no_chunk_work(setup: Setup) -> None:
    before = (setup.embedder.embedded_texts, setup.chunk_writes)
    report = setup.engine.run_cycle()
    assert report.policies.unchanged == report.policies.items_seen
    assert (setup.embedder.embedded_texts, setup.chunk_writes) == before


def test_membership_change_needs_no_chunk_work(setup: Setup) -> None:
    before = setup.chunk_writes
    edit_directory(setup.sources, GIULIA, groups=[*groups_of(setup.sources, GIULIA), "people-team"])
    setup.engine.run_cycle()
    assert SALARY in setup.visible(GIULIA, "salary bands")
    assert setup.chunk_writes == before


def test_body_edit_reembeds_only_that_policy(setup: Setup) -> None:
    edit_policy(setup.sources, "remote-work", "up to 30 working days", "up to 40 working days")
    report = setup.engine.run_cycle()
    assert (report.policies.updated, report.policies.reembedded) == (1, 1)
    assert setup.content_version_of_chunks(REMOTE) == {2}


def test_acl_change_updates_metadata_without_reembedding(setup: Setup) -> None:
    texts, writes = setup.embedder.embedded_texts, setup.chunk_writes
    edit_policy(
        setup.sources,
        "salary-bands",
        "allowed_groups: [people-team]",
        "allowed_groups: [people-team, engineering]",
    )
    report = setup.engine.run_cycle()
    assert (report.policies.metadata_updates, report.policies.reembedded) == (1, 0)
    assert (setup.embedder.embedded_texts, setup.chunk_writes) == (texts, writes)
    assert SALARY in setup.visible(GIULIA, "salary bands")


def test_deleted_policy_leaves_no_chunks(setup: Setup) -> None:
    (setup.sources / "policies" / "remote-work.md").unlink()
    report = setup.engine.run_cycle()
    assert report.policies.deleted == 1
    assert setup.repos.items.get(REMOTE) is None
    assert setup.repos.items.chunk_count(REMOTE) == 0


def test_missing_policy_folder_deletes_nothing(setup: Setup) -> None:
    count = len(setup.repos.items.content_hashes("policies"))
    for path in (setup.sources / "policies").glob("*.md"):
        path.unlink()
    (setup.sources / "policies").rmdir()
    report = setup.engine.run_cycle()
    assert report.policies.available is False and not report.ok
    assert len(setup.repos.items.content_hashes("policies")) == count


def test_embedding_failure_keeps_the_previous_version_until_the_next_cycle(setup: Setup) -> None:
    edit_policy(setup.sources, "remote-work", "up to 30 working days", "up to 40 working days")
    setup.embedder.failures = 1
    report = setup.engine.run_cycle()
    assert any(error["item_id"] == REMOTE for error in report.policies.errors)
    assert setup.repos.items.get(REMOTE).version == 1
    assert setup.content_version_of_chunks(REMOTE) == {1}
    assert setup.engine.run_cycle().policies.errors == []
    assert setup.content_version_of_chunks(REMOTE) == {2}


def test_reembed_rebuilds_the_chunks_from_the_stored_items(setup: Setup) -> None:
    before = setup.chunks
    report = setup.engine.reembed()
    assert report.errors == [] and report.reembedded == len(before)
    assert setup.chunks == before


def test_sync_state_is_recorded_per_source(setup: Setup) -> None:
    states = setup.repos.sync_states.all()
    assert set(states) == {"directory", "policies"}
    assert all(state.last_completed_at is not None for state in states.values())
