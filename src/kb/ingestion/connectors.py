"""Source connectors: the contract every source implements, and the two file-based sources.

See system-design.md §4.1: the rest of the system depends on the contract, never on a source.
The policy folder stands in for a document platform, the JSON directory for the HRIS (P-02).
"""

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Protocol

import yaml
from pydantic import ValidationError

from kb.errors import InvalidRecordError, SourceUnavailableError
from kb.ingestion.models import DirectorySnapshot, PolicyFrontMatter, PolicyRecord
from kb.models import (
    DIRECTORY_SOURCE,
    POLICY_SOURCE,
    Employee,
    ItemId,
    PrincipalId,
    group_principal,
    policy_item_id,
    policy_slug,
)

AclFidelity = Literal["exact", "coarse", "none"]


@dataclass(frozen=True, slots=True)
class Capabilities:
    change_events: bool
    delete_events: bool
    acl_fidelity: AclFidelity


@dataclass(frozen=True, slots=True)
class RecordRef:
    item_id: ItemId
    content_hash: str


class ContentConnector(Protocol):
    name: str

    def capabilities(self) -> Capabilities: ...

    def enumerate(self) -> list[RecordRef]: ...

    def fetch(self, item_id: ItemId) -> PolicyRecord: ...

    def acl(self, item_id: ItemId) -> list[PrincipalId]: ...


class PrincipalConnector(Protocol):
    name: str

    def capabilities(self) -> Capabilities: ...

    def principals(self) -> DirectorySnapshot: ...


FRONT_MATTER_DELIMITER = "---"


class PolicyConnector:
    """Reads policies from a folder of Markdown files with YAML front matter.

    Stands in for a document platform such as Confluence or Google Drive. The file name is
    the native ID and must match the front matter `id`.
    """

    name = POLICY_SOURCE

    def __init__(self, folder: Path) -> None:
        self.folder = folder

    def capabilities(self) -> Capabilities:
        return Capabilities(change_events=False, delete_events=False, acl_fidelity="exact")

    def enumerate(self) -> list[RecordRef]:
        if not self.folder.is_dir():
            raise SourceUnavailableError(f"policy folder not found: {self.folder}")
        return [
            RecordRef(item_id=policy_item_id(path.stem), content_hash=sha256(path.read_bytes()))
            for path in sorted(self.folder.glob("*.md"))
        ]

    def fetch(self, item_id: ItemId) -> PolicyRecord:
        path = self._path_for(item_id)
        if not path.is_file():
            raise InvalidRecordError(item_id, "record no longer exists in the source")
        raw_bytes = path.read_bytes()
        raw = raw_bytes.decode("utf-8")
        header, body = _split_front_matter(item_id, raw)
        front_matter = _parse_front_matter(item_id, header)
        if front_matter.id != path.stem:
            raise InvalidRecordError(
                item_id, f"front matter id '{front_matter.id}' does not match file name"
            )
        return PolicyRecord(
            item_id=item_id,
            source_path=str(path),
            front_matter=front_matter,
            body=body,
            raw=raw,
            content_hash=sha256(raw_bytes),
            body_hash=sha256(body.strip()),
        )

    def acl(self, item_id: ItemId) -> list[PrincipalId]:
        record = self.fetch(item_id)
        return sorted({group_principal(group) for group in record.front_matter.allowed_groups})

    def _path_for(self, item_id: ItemId) -> Path:
        return self.folder / f"{policy_slug(item_id)}.md"


def sha256(data: bytes | str) -> str:
    if isinstance(data, str):
        data = data.encode()
    return hashlib.sha256(data).hexdigest()


def _split_front_matter(item_id: str, raw: str) -> tuple[str, str]:
    lines = raw.splitlines(keepends=True)
    if not lines or lines[0].strip() != FRONT_MATTER_DELIMITER:
        raise InvalidRecordError(item_id, "missing front matter")
    for index, line in enumerate(lines[1:], start=1):
        if line.strip() == FRONT_MATTER_DELIMITER:
            return "".join(lines[1:index]), "".join(lines[index + 1 :])
    raise InvalidRecordError(item_id, "front matter is not closed")


def _parse_front_matter(item_id: str, header: str) -> PolicyFrontMatter:
    try:
        values = yaml.safe_load(header)
    except yaml.YAMLError as error:
        raise InvalidRecordError(item_id, f"invalid YAML front matter: {error}") from error
    if not isinstance(values, dict):
        raise InvalidRecordError(item_id, "front matter must be a mapping")
    try:
        return PolicyFrontMatter(**values)
    except ValidationError as error:
        problems = "; ".join(
            f"{'.'.join(str(part) for part in issue['loc'])}: {issue['msg']}"
            for issue in error.errors()
        )
        raise InvalidRecordError(item_id, f"invalid front matter: {problems}") from error


class DirectoryConnector:
    """Reads employees and their groups from a JSON file.

    Stands in for the HRIS and the identity provider. An unreadable file makes the whole
    source unavailable, so that a sync never deactivates every user because of one bad file.
    """

    name = DIRECTORY_SOURCE

    def __init__(self, path: Path) -> None:
        self.path = path

    def capabilities(self) -> Capabilities:
        return Capabilities(change_events=False, delete_events=False, acl_fidelity="exact")

    def principals(self) -> DirectorySnapshot:
        try:
            records = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            raise SourceUnavailableError(f"directory not readable: {error}") from error
        if not isinstance(records, list):
            raise SourceUnavailableError("directory must be a JSON list of employees")

        snapshot = DirectorySnapshot()
        seen: set[str] = set()
        for position, record in enumerate(records):
            record_id = (
                str(record.get("email", f"#{position}"))
                if isinstance(record, dict)
                else f"#{position}"
            )
            try:
                employee = Employee(**record)
            except (TypeError, ValidationError) as error:
                snapshot.invalid.append(InvalidRecordError(record_id, f"invalid employee: {error}"))
                continue
            if employee.email in seen:
                snapshot.invalid.append(InvalidRecordError(employee.email, "duplicate email"))
                continue
            seen.add(employee.email)
            snapshot.employees.append(employee)
        return snapshot
