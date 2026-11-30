from datetime import date

import pytest
from pydantic import ValidationError

from kb.ingestion.models import PolicyFrontMatter
from kb.ingestion.pipeline import item_from_policy
from kb.models import Employee, Section


def front_matter(**overrides):
    values = {
        "id": "parental-leave-it",
        "title": "Parental leave — Italy",
        "owner": "people",
        "language": "en",
        "countries": ["it"],
        "employment_types": ["employee"],
        "effective_from": "2026-01-01",
        "allowed_groups": ["all-employees"],
    }
    return PolicyFrontMatter(**(values | overrides))


def test_countries_are_normalized_to_uppercase() -> None:
    assert front_matter(countries=["it", "global"]).countries == ["IT", "GLOBAL"]


@pytest.mark.parametrize("country", ["ITA", "1T", ""])
def test_invalid_country_is_rejected(country: str) -> None:
    with pytest.raises(ValidationError):
        front_matter(countries=[country])


def test_effective_to_before_effective_from_is_rejected() -> None:
    with pytest.raises(ValidationError):
        front_matter(effective_to="2025-12-31")


def test_unknown_front_matter_field_is_rejected() -> None:
    with pytest.raises(ValidationError):
        front_matter(audience="everyone")


def test_invalid_slug_is_rejected() -> None:
    with pytest.raises(ValidationError):
        front_matter(id="Parental Leave")


def test_missing_allowed_groups_means_nobody_can_read() -> None:
    fm = front_matter(allowed_groups=[])
    item = item_from_policy(fm, [Section(path=["A"], text="x")], "p.md", "h", "b")
    assert item.acl == []


def test_item_uses_global_ids_and_group_principals() -> None:
    fm = front_matter(
        supersedes="parental-leave-it-2025", allowed_groups=["people-team", "managers"]
    )
    item = item_from_policy(fm, [], "p.md", "h", "b")
    assert item.item_id == "policies:policy:parental-leave-it"
    assert item.supersedes == "policies:policy:parental-leave-it-2025"
    assert item.acl == ["group:managers", "group:people-team"]
    assert item.effective_from == date(2026, 1, 1)


def test_employee_principals_include_user_and_groups() -> None:
    employee = Employee(
        email="Giulia.Rossi@example.com",
        name="Giulia Rossi",
        country="IT",
        employment_type="employee",
        department="engineering",
        groups=["all-employees", "engineering"],
    )
    assert employee.principals() == [
        "user:giulia.rossi@example.com",
        "group:all-employees",
        "group:engineering",
    ]
