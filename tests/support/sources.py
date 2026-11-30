"""Temporary copies of the sample sources, and edits that simulate changes in them."""

import json
import shutil
from datetime import date
from pathlib import Path

DATA = Path(__file__).resolve().parents[2] / "data" / "sources"
TODAY = date(2026, 11, 27)


def copy_sources(target: Path) -> Path:
    shutil.copytree(DATA, target / "sources")
    return target / "sources"


def edit_policy(sources: Path, slug: str, old: str, new: str) -> None:
    path = sources / "policies" / f"{slug}.md"
    text = path.read_text()
    assert old in text, f"{old!r} not in {slug}"
    path.write_text(text.replace(old, new))


def edit_directory(sources: Path, email: str, **changes) -> None:
    path = sources / "directory" / "employees.json"
    records = json.loads(path.read_text())
    for record in records:
        if record["email"] == email:
            record.update(changes)
    path.write_text(json.dumps(records, indent=2, ensure_ascii=False))


def groups_of(sources: Path, email: str) -> list[str]:
    records = json.loads((sources / "directory" / "employees.json").read_text())
    return next(record["groups"] for record in records if record["email"] == email)
