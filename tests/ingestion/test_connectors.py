import json
from pathlib import Path

import pytest

from kb.errors import InvalidRecordError, SourceUnavailableError
from kb.ingestion.connectors import DirectoryConnector, PolicyConnector

VALID_POLICY = """---
id: remote-work
title: Remote work
owner: people
language: en
countries: [GLOBAL]
employment_types: [employee]
effective_from: 2026-01-01
allowed_groups: [all-employees, managers]
---

# Remote work

## Hybrid work

Up to 3 days per week.
"""


def write(folder: Path, name: str, text: str) -> Path:
    path = folder / name
    path.write_text(text)
    return path


@pytest.fixture
def policy_folder(tmp_path: Path) -> Path:
    write(tmp_path, "remote-work.md", VALID_POLICY)
    return tmp_path


def test_enumerate_returns_global_ids_and_hashes(policy_folder: Path) -> None:
    refs = PolicyConnector(policy_folder).enumerate()
    assert [ref.item_id for ref in refs] == ["policies:policy:remote-work"]
    assert len(refs[0].content_hash) == 64


def test_enumerate_includes_malformed_files(policy_folder: Path) -> None:
    write(policy_folder, "broken.md", "no front matter here")
    ids = {ref.item_id for ref in PolicyConnector(policy_folder).enumerate()}
    assert "policies:policy:broken" in ids


def test_content_hash_changes_with_content(policy_folder: Path) -> None:
    connector = PolicyConnector(policy_folder)
    before = connector.enumerate()[0].content_hash
    write(policy_folder, "remote-work.md", VALID_POLICY.replace("3 days", "2 days"))
    assert connector.enumerate()[0].content_hash != before


def test_fetch_parses_front_matter_and_body(policy_folder: Path) -> None:
    record = PolicyConnector(policy_folder).fetch("policies:policy:remote-work")
    assert record.front_matter.title == "Remote work"
    assert record.body.lstrip().startswith("# Remote work")
    assert record.source_path.endswith("remote-work.md")


def test_body_hash_ignores_front_matter_changes(policy_folder: Path) -> None:
    connector = PolicyConnector(policy_folder)
    before = connector.fetch("policies:policy:remote-work")
    write(policy_folder, "remote-work.md", VALID_POLICY.replace("managers]", "people-team]"))
    after = connector.fetch("policies:policy:remote-work")
    assert after.body_hash == before.body_hash
    assert after.content_hash != before.content_hash


def test_acl_maps_allowed_groups_to_principals(policy_folder: Path) -> None:
    acl = PolicyConnector(policy_folder).acl("policies:policy:remote-work")
    assert acl == ["group:all-employees", "group:managers"]


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("no front matter here", "missing front matter"),
        ("---\nid: broken\n", "front matter is not closed"),
        ("---\nid: [unclosed\n---\nbody", "invalid YAML"),
        ("---\n- a list\n---\nbody", "must be a mapping"),
        ("---\nid: broken\ntitle: x\n---\nbody", "invalid front matter"),
        (VALID_POLICY.replace("id: remote-work", "id: broken-2"), "does not match file name"),
    ],
)
def test_fetch_reports_malformed_records_with_reason(
    tmp_path: Path, text: str, reason: str
) -> None:
    write(tmp_path, "broken.md", text)
    with pytest.raises(InvalidRecordError) as error:
        PolicyConnector(tmp_path).fetch("policies:policy:broken")
    assert error.value.item_id == "policies:policy:broken"
    assert reason in error.value.reason


def test_fetch_of_a_removed_file_is_reported(policy_folder: Path) -> None:
    with pytest.raises(InvalidRecordError):
        PolicyConnector(policy_folder).fetch("policies:policy:missing")


def test_missing_folder_is_unavailable(tmp_path: Path) -> None:
    with pytest.raises(SourceUnavailableError):
        PolicyConnector(tmp_path / "missing").enumerate()


def employee(email: str, **overrides) -> dict:
    return {
        "email": email,
        "name": "Test User",
        "country": "IT",
        "employment_type": "employee",
        "department": "engineering",
        "groups": ["all-employees"],
    } | overrides


def test_directory_returns_valid_employees_and_reports_invalid_ones(tmp_path: Path) -> None:
    records = [
        employee("a@example.com"),
        employee("b@example.com", country="Italy"),
        employee("A@example.com"),
        "not an object",
    ]
    path = write(tmp_path, "employees.json", json.dumps(records))
    snapshot = DirectoryConnector(path).principals()
    assert [e.email for e in snapshot.employees] == ["a@example.com"]
    reasons = [error.reason for error in snapshot.invalid]
    assert len(reasons) == 3
    assert any("duplicate email" in reason for reason in reasons)


@pytest.mark.parametrize("content", ["{not json", '{"email": "a@example.com"}'])
def test_unreadable_directory_is_unavailable(tmp_path: Path, content: str) -> None:
    path = write(tmp_path, "employees.json", content)
    with pytest.raises(SourceUnavailableError):
        DirectoryConnector(path).principals()


def test_missing_directory_file_is_unavailable(tmp_path: Path) -> None:
    with pytest.raises(SourceUnavailableError):
        DirectoryConnector(tmp_path / "missing.json").principals()


def test_real_corpus_is_fully_valid() -> None:
    root = Path(__file__).resolve().parents[2] / "data" / "sources"
    connector = PolicyConnector(root / "policies")
    for ref in connector.enumerate():
        connector.fetch(ref.item_id)
    assert DirectoryConnector(root / "directory" / "employees.json").principals().invalid == []


def test_crlf_files_hash_the_same_in_enumerate_and_fetch(tmp_path: Path) -> None:
    (tmp_path / "remote-work.md").write_bytes(VALID_POLICY.replace("\n", "\r\n").encode())
    connector = PolicyConnector(tmp_path)
    ref = connector.enumerate()[0]
    record = connector.fetch(ref.item_id)
    assert record.content_hash == ref.content_hash
    assert record.front_matter.id == "remote-work"
