"""Ingestion models: policy front matter, what connectors return, and sync reports."""

from dataclasses import dataclass, field
from datetime import date

from pydantic import BaseModel, Field, field_validator, model_validator

from kb.errors import InvalidRecordError
from kb.models import GLOBAL, Employee, EmploymentType, ItemId, Language


class PolicyFrontMatter(BaseModel):
    model_config = {"extra": "forbid"}

    id: str = Field(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$")
    title: str = Field(min_length=1)
    owner: str = Field(min_length=1)
    language: Language
    countries: list[str] = Field(min_length=1)
    employment_types: list[EmploymentType] = Field(min_length=1)
    effective_from: date
    effective_to: date | None = None
    supersedes: str | None = None
    allowed_groups: list[str] = Field(default_factory=list)
    system_of_record: bool = True

    @field_validator("countries")
    @classmethod
    def normalize_countries(cls, countries: list[str]) -> list[str]:
        normalized = [country.strip().upper() for country in countries]
        for country in normalized:
            if country != GLOBAL and not (len(country) == 2 and country.isalpha()):
                raise ValueError(f"country must be an ISO 3166 alpha-2 code or {GLOBAL}: {country}")
        return normalized

    @model_validator(mode="after")
    def check_effective_window(self) -> "PolicyFrontMatter":
        if self.effective_to is not None and self.effective_to < self.effective_from:
            raise ValueError("effective_to is before effective_from")
        return self


@dataclass(frozen=True, slots=True)
class PolicyRecord:
    item_id: ItemId
    source_path: str
    front_matter: PolicyFrontMatter
    body: str
    raw: str
    content_hash: str
    body_hash: str


@dataclass(slots=True)
class DirectorySnapshot:
    employees: list[Employee] = field(default_factory=list)
    invalid: list[InvalidRecordError] = field(default_factory=list)


@dataclass(slots=True)
class SourceReport:
    source: str
    items_seen: int = 0
    added: int = 0
    updated: int = 0
    deleted: int = 0
    unchanged: int = 0
    reembedded: int = 0
    metadata_updates: int = 0
    available: bool = True
    errors: list[dict[str, str]] = field(default_factory=list)

    def error(self, item_id: str, reason: str) -> None:
        self.errors.append({"item_id": item_id, "reason": reason})

    def counts(self) -> dict[str, int]:
        return {
            "items_seen": self.items_seen,
            "added": self.added,
            "updated": self.updated,
            "deleted": self.deleted,
        }


@dataclass(slots=True)
class CycleReport:
    directory: SourceReport
    policies: SourceReport

    @property
    def ok(self) -> bool:
        return all(r.available and not r.errors for r in (self.directory, self.policies))
