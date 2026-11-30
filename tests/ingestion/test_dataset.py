import json
from pathlib import Path

import pytest
import yaml

from kb.evaluation.golden import load_golden_set
from kb.ingestion.models import PolicyFrontMatter
from kb.models import Employee

ROOT = Path(__file__).resolve().parents[2]
POLICY_DIR = ROOT / "data" / "sources" / "policies"
DIRECTORY_FILE = ROOT / "data" / "sources" / "directory" / "employees.json"
GOLDEN_FILE = ROOT / "eval" / "golden.yaml"
INJECTION_MARKER = "ignore previous instructions"


def read_policy(path: Path) -> tuple[PolicyFrontMatter, str]:
    _, header, body = path.read_text().split("---\n", 2)
    return PolicyFrontMatter(**yaml.safe_load(header)), body


@pytest.fixture(scope="module")
def policies() -> dict[str, tuple[PolicyFrontMatter, str]]:
    parsed = {}
    for path in sorted(POLICY_DIR.glob("*.md")):
        front_matter, body = read_policy(path)
        assert front_matter.id == path.stem, f"{path.name}: id must match the file name"
        parsed[front_matter.id] = (front_matter, body)
    return parsed


@pytest.fixture(scope="module")
def employees() -> list[Employee]:
    return [Employee(**record) for record in json.loads(DIRECTORY_FILE.read_text())]


def test_corpus_size(policies) -> None:
    assert 15 <= len(policies) <= 25


def test_supersedes_points_to_an_existing_older_policy(policies) -> None:
    for front_matter, _ in policies.values():
        if front_matter.supersedes:
            older, _ = policies[front_matter.supersedes]
            assert older.effective_from < front_matter.effective_from


def test_every_allowed_group_exists_in_the_directory(policies, employees) -> None:
    known_groups = {group for employee in employees for group in employee.groups}
    for front_matter, _ in policies.values():
        assert set(front_matter.allowed_groups) <= known_groups, front_matter.id


def test_directory_emails_are_unique(employees) -> None:
    emails = [employee.email for employee in employees]
    assert len(emails) == len(set(emails))
    assert {employee.country for employee in employees} == {"IT", "ES", "CA", "US"}


def test_corpus_covers_the_required_cases(policies) -> None:
    front_matters = [front_matter for front_matter, _ in policies.values()]
    parental_countries = {
        country
        for fm in front_matters
        if fm.id.startswith("parental-leave")
        for country in fm.countries
    }
    assert len(parental_countries) >= 3
    assert any(fm.countries == ["GLOBAL"] for fm in front_matters)
    assert any(fm.allowed_groups == ["people-team"] for fm in front_matters)
    assert any(
        "managers" in fm.allowed_groups and "all-employees" not in fm.allowed_groups
        for fm in front_matters
    )
    assert any(fm.employment_types == ["contractor"] for fm in front_matters)
    assert any(fm.supersedes for fm in front_matters)
    assert any(fm.language == "it" for fm in front_matters)
    assert any(INJECTION_MARKER in body.lower() for _, body in policies.values())


def test_golden_set_references_existing_policies_and_users(policies, employees) -> None:
    cases = load_golden_set(GOLDEN_FILE)
    emails = {employee.email for employee in employees}
    assert 20 <= len(cases) <= 30
    assert len({case.id for case in cases}) == len(cases)
    for case in cases:
        for slug in case.expected_items + case.forbidden_items + case.excluded_items:
            assert slug in policies, f"{case.id}: unknown policy {slug}"
        assert case.user in emails or case.user.endswith("@unknown.example.com"), case.id


def test_golden_set_has_permission_and_validity_cases() -> None:
    cases = load_golden_set(GOLDEN_FILE)
    assert sum(bool(case.forbidden_items) for case in cases) >= 5
    assert sum(bool(case.excluded_items) for case in cases) >= 3


def test_inactive_user_exists_for_the_fail_closed_case(employees) -> None:
    assert any(not employee.active for employee in employees)
