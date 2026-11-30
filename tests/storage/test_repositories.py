from datetime import date

import pytest
from sqlalchemy import inspect

from kb.errors import SchemaOutdatedError
from kb.ingestion.pipeline import chunk_item, embed_chunks
from kb.models import Employee, KnowledgeItem, Section
from kb.providers.fake import FakeEmbeddingProvider
from kb.storage.database import Database, Repositories, downgrade, upgrade
from kb.storage.repositories import AuditEntry, ItemWrite

pytestmark = pytest.mark.integration


def item(slug: str = "remote-work", **overrides) -> KnowledgeItem:
    values = {
        "item_id": f"policies:policy:{slug}",
        "source": "policies",
        "source_path": f"/data/{slug}.md",
        "title": "Remote work",
        "language": "en",
        "owner": "people",
        "countries": ["GLOBAL"],
        "employment_types": ["employee"],
        "effective_from": date(2026, 1, 1),
        "effective_to": None,
        "supersedes": None,
        "system_of_record": True,
        "acl": ["group:all-employees"],
        "sections": [Section(path=["Hybrid work"], text="Up to 3 days.")],
        "content_hash": "c1",
        "body_hash": "b1",
    }
    return KnowledgeItem(**(values | overrides))


def save(repos: Repositories, new: KnowledgeItem, *, raw: str) -> ItemWrite:
    """Writes the item with new chunks when its content changed, as the sync engine does."""
    stored = repos.items.get(new.item_id)
    if stored is not None and not stored.content_changed(new):
        return repos.items.upsert(new, raw=raw, chunks=None)
    version = 1 if stored is None else stored.content_version + 1
    chunks = embed_chunks(chunk_item(new, version), FakeEmbeddingProvider())
    return repos.items.upsert(new, raw=raw, chunks=chunks)


def employee(email: str, groups: list[str], **overrides) -> Employee:
    values = {
        "email": email,
        "name": "Test",
        "country": "IT",
        "employment_type": "employee",
        "department": "engineering",
        "groups": groups,
    }
    return Employee(**(values | overrides))


def test_migrations_downgrade_and_upgrade_again(database: Database) -> None:
    downgrade(database.url, "base")
    assert inspect(database.engine).get_table_names() == ["alembic_version"]
    with pytest.raises(SchemaOutdatedError, match="kb db upgrade"):
        database.check_schema()
    upgrade(database.url)
    upgrade(database.url)
    database.check_schema()
    assert len(inspect(database.engine).get_table_names()) == 9


def test_new_item_gets_version_one(repos: Repositories) -> None:
    write = save(repos, item(), raw="raw v1")
    assert (write.is_new, write.changed, write.body_changed) == (True, True, True)
    stored = repos.items.get("policies:policy:remote-work")
    assert stored.version == 1 and stored.content_version == 1
    assert stored.acl == ["group:all-employees"]
    assert stored.sections[0].path == ["Hybrid work"]
    assert repos.items.chunk_count(stored.item_id) == 1


def test_unchanged_item_is_a_no_op(repos: Repositories) -> None:
    save(repos, item(), raw="raw v1")
    write = save(repos, item(), raw="raw v1")
    assert write.changed is False
    assert repos.items.raw_version_count("policies:policy:remote-work") == 1


def test_metadata_change_keeps_content_version(repos: Repositories) -> None:
    save(repos, item(), raw="raw v1")
    write = save(repos, item(content_hash="c2", acl=["group:managers"]), raw="raw v2")
    assert (write.version, write.content_version, write.body_changed) == (2, 1, False)
    stored = repos.items.get("policies:policy:remote-work")
    assert stored.acl == ["group:managers"]
    assert repos.items.raw_version_count("policies:policy:remote-work") == 2


def test_body_change_bumps_content_version(repos: Repositories) -> None:
    save(repos, item(), raw="raw v1")
    write = save(repos, item(content_hash="c2", body_hash="b2"), raw="raw v2")
    assert (write.version, write.content_version, write.body_changed) == (2, 2, True)


def test_all_lists_items_in_id_order(repos: Repositories) -> None:
    save(repos, item("b"), raw="b")
    save(repos, item("a"), raw="a")
    assert [i.item_id for i in repos.items.all()] == ["policies:policy:a", "policies:policy:b"]


def test_delete_cascades_to_acl_raw_versions_and_chunks(repos: Repositories) -> None:
    save(repos, item(), raw="raw v1")
    assert repos.items.delete("policies:policy:remote-work") is True
    assert repos.items.get("policies:policy:remote-work") is None
    assert repos.items.raw_version_count("policies:policy:remote-work") == 0
    assert repos.items.chunk_count("policies:policy:remote-work") == 0
    assert (
        repos.items.readable_ids(["policies:policy:remote-work"], ["group:all-employees"]) == set()
    )
    assert repos.items.delete("policies:policy:remote-work") is False


def test_item_hashes_by_source(repos: Repositories) -> None:
    save(repos, item("a"), raw="a")
    assert repos.items.content_hashes("policies") == {"policies:policy:a": "c1"}
    assert repos.items.content_hashes("other") == {}


def test_superseded_only_by_currently_effective_items(repos: Repositories) -> None:
    save(repos, item("old"), raw="old")
    save(repos, item("current", supersedes="policies:policy:old"), raw="c")
    save(repos, item("future-target"), raw="f")
    save(
        repos,
        item("future", supersedes="policies:policy:future-target", effective_from=date(2027, 1, 1)),
        raw="x",
    )
    assert repos.items.superseded_ids(date(2026, 6, 1)) == {"policies:policy:old"}
    assert repos.items.superseded_ids(date(2027, 6, 1)) == {
        "policies:policy:old",
        "policies:policy:future-target",
    }


def test_directory_replace_tracks_changes_and_deactivates_missing_users(
    repos: Repositories,
) -> None:
    first = repos.principals.replace_directory(
        [employee("a@example.com", ["all-employees"]), employee("b@example.com", ["all-employees"])]
    )
    assert (first.added, first.updated, first.deactivated) == (2, 0, 0)
    second = repos.principals.replace_directory(
        [employee("a@example.com", ["all-employees", "people-team"], country="ES")]
    )
    assert (second.added, second.updated, second.deactivated) == (0, 1, 1)
    assert repos.principals.principals_for("A@example.com") == [
        "user:a@example.com",
        "group:all-employees",
        "group:people-team",
    ]
    assert repos.principals.active_employee("a@example.com").country == "ES"
    assert repos.principals.principals_for("b@example.com") == []
    assert repos.principals.principals_for("nobody@example.com") == []
    third = repos.principals.replace_directory(
        [employee("a@example.com", ["all-employees"], country="ES")]
    )
    assert (third.added, third.updated, third.deactivated) == (0, 1, 0)


def test_inactive_employee_has_no_principals(repos: Repositories) -> None:
    repos.principals.replace_directory([employee("a@example.com", ["all-employees"], active=False)])
    assert repos.principals.principals_for("a@example.com") == []


def test_readable_item_ids_intersects_acl_and_principals(repos: Repositories) -> None:
    save(repos, item("public"), raw="p")
    save(repos, item("restricted", acl=["group:people-team"]), raw="r")
    save(repos, item("nobody", acl=[]), raw="n")
    ids = ["policies:policy:public", "policies:policy:restricted", "policies:policy:nobody"]
    assert repos.items.readable_ids(ids, ["group:all-employees"]) == {"policies:policy:public"}
    assert repos.items.readable_ids(ids, ["group:people-team", "group:all-employees"]) == {
        "policies:policy:public",
        "policies:policy:restricted",
    }
    assert repos.items.readable_ids(ids, []) == set()


def test_sync_state_round_trip(repos: Repositories) -> None:
    repos.sync_states.start("policies")
    repos.sync_states.complete(
        "policies",
        counts={"items_seen": 3, "added": 3},
        errors=[{"item_id": "x", "reason": "bad"}],
    )
    state = repos.sync_states.all()["policies"]
    assert state.items_seen == 3 and state.added == 3 and state.deleted == 0
    assert state.last_completed_at >= state.last_started_at
    assert state.errors == [{"item_id": "x", "reason": "bad"}]


def test_audit_entries_are_written(repos: Repositories) -> None:
    written = AuditEntry(
        user_email="a@example.com",
        agent="kb-agent",
        tool="search_policies",
        query_hash="h",
        returned_item_ids=["policies:policy:a"],
    )
    repos.audit.write(written)
    assert repos.audit.entries() == [written]


def test_a_more_restricted_new_version_does_not_hide_the_old_one(repos: Repositories) -> None:
    save(repos, item("old"), raw="old")
    save(repos, item("draft", supersedes="policies:policy:old", acl=["group:people-team"]), raw="d")
    assert repos.items.superseded_ids(date(2026, 6, 1)) == set()
    save(
        repos,
        item(
            "draft",
            supersedes="policies:policy:old",
            acl=["group:people-team", "group:all-employees"],
            content_hash="c2",
        ),
        raw="d2",
    )
    assert repos.items.superseded_ids(date(2026, 6, 1)) == {"policies:policy:old"}
