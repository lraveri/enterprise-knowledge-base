"""Golden evaluation cases: who asks what, and which policies must or must not come back."""

from pathlib import Path

import yaml
from pydantic import BaseModel, Field


class GoldenCase(BaseModel):
    model_config = {"extra": "forbid"}

    id: str
    user: str
    question: str
    expected_items: list[str] = Field(
        description="Policy slugs that should appear in the top evidence records."
    )
    forbidden_items: list[str] = Field(
        default_factory=list,
        description="Policy slugs the user must never see; any hit is a permission leak.",
    )
    excluded_items: list[str] = Field(
        default_factory=list,
        description="Readable policy slugs not currently effective; a hit is a validity error.",
    )


def load_golden_set(path: Path) -> list[GoldenCase]:
    return [GoldenCase(**case) for case in yaml.safe_load(path.read_text())]
