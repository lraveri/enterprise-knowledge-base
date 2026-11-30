"""Retrieval models: the evidence returned to agents, search results and source freshness."""

from dataclasses import dataclass, field
from datetime import date, datetime

from pydantic import BaseModel

from kb.models import ItemId


class Evidence(BaseModel):
    item_id: ItemId
    title: str
    section_path: list[str]
    text: str
    source_path: str
    version: int
    effective_from: date
    effective_to: date | None
    applies_to_user: bool
    synced_at: datetime
    stale: bool
    flags: list[str]
    score: float

    @property
    def citation(self) -> str:
        section = " › ".join(self.section_path)
        return f"[{self.item_id} §{section}]"


@dataclass(frozen=True, slots=True)
class SearchResult:
    evidence: list[Evidence] = field(default_factory=list)
    user_known: bool = True


@dataclass(frozen=True, slots=True)
class SourceStatus:
    source: str
    last_completed_at: datetime | None
    within_slo: bool
    items_seen: int
    errors: list[dict[str, str]]
