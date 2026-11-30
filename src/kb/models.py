"""Models shared by more than one feature: identifiers, knowledge items, chunks and employees.

Global item IDs are `<source>:<type>:<native id>` and principals are `group:` or `user:`; distinct
types keep them from being mixed up with plain strings. See system-design.md §5.2 for the
production KnowledgeItem these models simplify.
"""

from datetime import date, datetime
from typing import Literal, NewType

from pydantic import BaseModel, Field, field_validator

ItemId = NewType("ItemId", str)
PrincipalId = NewType("PrincipalId", str)

GLOBAL = "GLOBAL"
POLICY_SOURCE = "policies"
DIRECTORY_SOURCE = "directory"
POLICY_PREFIX = f"{POLICY_SOURCE}:policy:"


def policy_item_id(slug: str) -> ItemId:
    return ItemId(f"{POLICY_PREFIX}{slug}")


def policy_slug(item_id: str) -> str:
    return item_id.removeprefix(POLICY_PREFIX)


def group_principal(group: str) -> PrincipalId:
    return PrincipalId(f"group:{group}")


def user_principal(email: str) -> PrincipalId:
    return PrincipalId(f"user:{email.lower()}")


Language = Literal["en", "it", "es"]
EmploymentType = Literal["employee", "contractor"]


class Section(BaseModel):
    path: list[str]
    text: str


class KnowledgeItem(BaseModel):
    item_id: ItemId
    source: str
    source_path: str
    title: str
    language: Language
    owner: str
    countries: list[str]
    employment_types: list[EmploymentType]
    effective_from: date
    effective_to: date | None
    supersedes: ItemId | None
    system_of_record: bool
    acl: list[PrincipalId]
    sections: list[Section]
    content_hash: str
    body_hash: str


class Employee(BaseModel):
    model_config = {"extra": "forbid"}

    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+$")
    name: str
    country: str = Field(pattern=r"^[A-Z]{2}$")
    employment_type: EmploymentType
    department: str
    groups: list[str] = Field(default_factory=list)
    active: bool = True

    @field_validator("email")
    @classmethod
    def lowercase_email(cls, email: str) -> str:
        return email.lower()

    def principals(self) -> list[PrincipalId]:
        return [user_principal(self.email), *(group_principal(group) for group in self.groups)]


class Chunk(BaseModel):
    chunk_id: str
    item_id: ItemId
    version: int
    ordinal: int
    section_path: list[str]
    header: str
    text: str
    language: Language
    flags: list[str] = Field(default_factory=list)
    embedding: list[float] | None = None
    embedding_model: str | None = None


class StoredItem(KnowledgeItem):
    version: int
    content_version: int
    synced_at: datetime

    def content_changed(self, item: KnowledgeItem) -> bool:
        """True when the new item needs new chunks: the body or the title, used in headers, changed."""
        return self.body_hash != item.body_hash or self.title != item.title
