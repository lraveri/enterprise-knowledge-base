"""PostgreSQL repositories for items, principals, sync state and the audit log.

Every public method runs in its own transaction (`sessions.begin()`). An item is written with its
ACL, raw version and chunks in one transaction, so search never sees an item half updated, and a
deletion removes every derived row at once. Rows are mapped to domain objects before they leave.
"""

from collections import defaultdict
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, datetime

from sqlalchemy import Select, delete, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, aliased, sessionmaker
from sqlalchemy.sql.elements import ColumnElement

from kb.errors import StoreError
from kb.models import Chunk, Employee, ItemId, KnowledgeItem, PrincipalId, StoredItem
from kb.storage.models import (
    TEXT_SEARCH_CONFIGS,
    AuditLogRow,
    ChunkRow,
    ItemAclRow,
    ItemRow,
    MembershipRow,
    PrincipalRow,
    RawVersionRow,
    SyncStateRow,
)


@dataclass(frozen=True, slots=True)
class ItemWrite:
    item_id: ItemId
    version: int
    content_version: int
    is_new: bool
    changed: bool
    body_changed: bool


@dataclass(frozen=True, slots=True)
class DirectoryWrite:
    added: int
    updated: int
    deactivated: int


@dataclass(frozen=True, slots=True)
class SyncState:
    source: str
    last_started_at: datetime | None
    last_completed_at: datetime | None
    items_seen: int
    added: int
    updated: int
    deleted: int
    errors: list[dict[str, str]]


@dataclass(frozen=True, slots=True)
class AuditEntry:
    user_email: str
    agent: str
    tool: str
    query_hash: str | None
    returned_item_ids: list[ItemId]


SYNC_COUNTERS = ("items_seen", "added", "updated", "deleted")


class _Repository:
    def __init__(self, sessions: sessionmaker[Session]) -> None:
        self._sessions = sessions

    @contextmanager
    def _transaction(self) -> Iterator[Session]:
        """One transaction per call; database errors leave as StoreError."""
        try:
            with self._sessions.begin() as session:
                yield session
        except SQLAlchemyError as error:
            raise StoreError(f"{type(self).__name__}: {error}") from error


class ItemRepository(_Repository):
    def content_hashes(self, source: str) -> dict[ItemId, str]:
        with self._transaction() as session:
            rows = session.execute(
                select(ItemRow.item_id, ItemRow.content_hash).where(ItemRow.source == source)
            )
            return {row.item_id: row.content_hash for row in rows}

    def upsert(self, item: KnowledgeItem, *, raw: str, chunks: list[Chunk] | None) -> ItemWrite:
        """Writes the item, its ACL, a raw version and, when the content changed, its new chunks.

        `version` changes on any change and `content_version` only on a body or title change; a
        content change without chunks is refused, so stored chunks always match the content.
        """
        with self._transaction() as session:
            current = session.get(ItemRow, item.item_id, with_for_update=True)
            if current is not None and current.content_hash == item.content_hash:
                return ItemWrite(
                    item_id=item.item_id,
                    version=current.version,
                    content_version=current.content_version,
                    is_new=False,
                    changed=False,
                    body_changed=False,
                )
            is_new = current is None
            body_changed = (
                current is None
                or current.body_hash != item.body_hash
                or current.title != item.title
            )
            if body_changed and chunks is None:
                raise StoreError(f"{item.item_id}: content changed but no chunks were given")
            version = 1 if current is None else current.version + 1
            content_version = 1 if current is None else current.content_version + int(body_changed)
            values = item.model_dump(exclude={"acl", "sections"}) | {
                "sections": [section.model_dump() for section in item.sections],
                "version": version,
                "content_version": content_version,
                "synced_at": func.now(),
            }
            statement = insert(ItemRow).values(values)
            session.execute(
                statement.on_conflict_do_update(
                    index_elements=[ItemRow.item_id],
                    set_={key: statement.excluded[key] for key in values if key != "item_id"},
                )
            )
            session.execute(delete(ItemAclRow).where(ItemAclRow.item_id == item.item_id))
            if item.acl:
                session.execute(
                    insert(ItemAclRow),
                    [{"item_id": item.item_id, "principal": principal} for principal in item.acl],
                )
            session.add(
                RawVersionRow(
                    item_id=item.item_id,
                    version=version,
                    content_hash=item.content_hash,
                    raw=raw,
                )
            )
            if body_changed and chunks is not None:
                _write_chunks(session, item.item_id, content_version, chunks)
            return ItemWrite(
                item_id=item.item_id,
                version=version,
                content_version=content_version,
                is_new=is_new,
                changed=True,
                body_changed=body_changed,
            )

    def delete(self, item_id: ItemId) -> bool:
        with self._transaction() as session:
            deleted = session.scalars(
                delete(ItemRow).where(ItemRow.item_id == item_id).returning(ItemRow.item_id)
            ).all()
            return bool(deleted)

    def get(self, item_id: ItemId) -> StoredItem | None:
        return self.get_many([item_id]).get(item_id)

    def get_many(self, item_ids: list[ItemId]) -> dict[ItemId, StoredItem]:
        if not item_ids:
            return {}
        items = self._select(select(ItemRow).where(ItemRow.item_id.in_(item_ids)))
        return {item.item_id: item for item in items}

    def replace_chunks(self, item_id: ItemId, chunks: list[Chunk]) -> None:
        """Replaces the chunks of the current content, for example after an embedding model change."""
        with self._transaction() as session:
            current = session.get(ItemRow, item_id, with_for_update=True)
            if current is None:
                raise StoreError(f"{item_id}: no such item")
            _write_chunks(session, item_id, current.content_version, chunks)

    def all(self) -> list[StoredItem]:
        return self._select(select(ItemRow))

    def chunk_count(self, item_id: ItemId | None = None) -> int:
        statement = select(func.count()).select_from(ChunkRow)
        if item_id is not None:
            statement = statement.where(ChunkRow.item_id == item_id)
        with self._transaction() as session:
            return session.scalar(statement) or 0

    def raw_version_count(self, item_id: ItemId) -> int:
        with self._transaction() as session:
            count = session.scalar(
                select(func.count())
                .select_from(RawVersionRow)
                .where(RawVersionRow.item_id == item_id)
            )
            return count or 0

    def superseded_ids(self, today: date) -> set[ItemId]:
        """Items replaced by a currently effective item that is readable by everyone who could read them.

        If the new version is more restricted than the old one, the old one stays visible, so
        nobody loses a valid policy they cannot replace with the new one.
        """
        with self._transaction() as session:
            return {
                ItemId(item_id)
                for item_id in session.scalars(superseded_ids_statement(today))
                if item_id is not None
            }

    def readable_ids(self, item_ids: list[ItemId], principals: list[PrincipalId]) -> set[ItemId]:
        if not item_ids or not principals:
            return set()
        with self._transaction() as session:
            return set(
                session.scalars(
                    select(ItemAclRow.item_id)
                    .where(ItemAclRow.item_id.in_(item_ids), ItemAclRow.principal.in_(principals))
                    .distinct()
                )
            )

    def _select(self, statement: Select[ItemRow]) -> list[StoredItem]:
        with self._transaction() as session:
            rows = list(session.scalars(statement.order_by(ItemRow.item_id)))
            acl: dict[str, list[str]] = defaultdict(list)
            for item_id, principal in session.execute(
                select(ItemAclRow.item_id, ItemAclRow.principal)
                .where(ItemAclRow.item_id.in_([row.item_id for row in rows]))
                .order_by(ItemAclRow.item_id, ItemAclRow.principal)
            ):
                acl[item_id].append(principal)
            return [_stored_item(row, acl[row.item_id]) for row in rows]


class PrincipalRepository(_Repository):
    def replace_directory(self, employees: list[Employee]) -> DirectoryWrite:
        """Replaces principals and memberships with the snapshot; missing users are deactivated."""
        with self._transaction() as session:
            known = {row.email: row for row in session.scalars(select(PrincipalRow))}
            known_groups = _groups_by_email(session, known)
            added = updated = 0
            for employee in employees:
                previous = known.get(employee.email)
                groups = _active_groups(employee)
                if previous is None:
                    added += 1
                elif (
                    _principal_changed(previous, employee) or known_groups[employee.email] != groups
                ):
                    updated += 1
                values = employee.model_dump(exclude={"groups"})
                statement = insert(PrincipalRow).values(values)
                session.execute(
                    statement.on_conflict_do_update(
                        index_elements=[PrincipalRow.email],
                        set_={
                            **{key: statement.excluded[key] for key in values if key != "email"},
                            "updated_at": func.now(),
                        },
                    )
                )
            listed = [employee.email for employee in employees]
            deactivated = len(
                session.scalars(
                    update(PrincipalRow)
                    .where(PrincipalRow.active, PrincipalRow.email.not_in(listed))
                    .values(active=False, updated_at=func.now())
                    .returning(PrincipalRow.email)
                ).all()
            )
            session.execute(delete(MembershipRow))
            memberships = [
                {"email": employee.email, "group_name": group}
                for employee in employees
                for group in _active_groups(employee)
            ]
            if memberships:
                session.execute(insert(MembershipRow), memberships)
            return DirectoryWrite(added=added, updated=updated, deactivated=deactivated)

    def active_employee(self, email: str) -> Employee | None:
        with self._transaction() as session:
            row = session.scalar(
                select(PrincipalRow).where(PrincipalRow.email == email.lower(), PrincipalRow.active)
            )
            if row is None:
                return None
            groups = _groups_by_email(session, [row.email])[row.email]
            return Employee.model_validate(
                {
                    "email": row.email,
                    "name": row.name,
                    "country": row.country,
                    "employment_type": row.employment_type,
                    "department": row.department,
                    "groups": groups,
                    "active": True,
                }
            )

    def principals_for(self, email: str) -> list[PrincipalId]:
        employee = self.active_employee(email)
        return employee.principals() if employee else []


class SyncStateRepository(_Repository):
    def start(self, source: str) -> None:
        statement = insert(SyncStateRow).values(source=source, last_started_at=func.now())
        with self._transaction() as session:
            session.execute(
                statement.on_conflict_do_update(
                    index_elements=[SyncStateRow.source], set_={"last_started_at": func.now()}
                )
            )

    def complete(
        self, source: str, *, counts: dict[str, int], errors: list[dict[str, str]]
    ) -> None:
        values = {counter: counts.get(counter, 0) for counter in SYNC_COUNTERS}
        with self._transaction() as session:
            session.execute(
                update(SyncStateRow)
                .where(SyncStateRow.source == source)
                .values(**values, errors=errors, last_completed_at=func.now())
            )

    def fail(self, source: str, errors: list[dict[str, str]]) -> None:
        with self._transaction() as session:
            session.execute(
                update(SyncStateRow).where(SyncStateRow.source == source).values(errors=errors)
            )

    def all(self) -> dict[str, SyncState]:
        with self._transaction() as session:
            return {
                row.source: SyncState(
                    source=row.source,
                    last_started_at=row.last_started_at,
                    last_completed_at=row.last_completed_at,
                    items_seen=row.items_seen,
                    added=row.added,
                    updated=row.updated,
                    deleted=row.deleted,
                    errors=row.errors,
                )
                for row in session.scalars(select(SyncStateRow).order_by(SyncStateRow.source))
            }


class AuditRepository(_Repository):
    def write(self, entry: AuditEntry) -> None:
        with self._transaction() as session:
            session.add(
                AuditLogRow(
                    user_email=entry.user_email,
                    agent=entry.agent,
                    tool=entry.tool,
                    query_hash=entry.query_hash,
                    returned_item_ids=entry.returned_item_ids,
                )
            )

    def entries(self) -> list[AuditEntry]:
        with self._transaction() as session:
            return [
                AuditEntry(
                    user_email=row.user_email,
                    agent=row.agent,
                    tool=row.tool,
                    query_hash=row.query_hash,
                    returned_item_ids=[ItemId(item_id) for item_id in row.returned_item_ids],
                )
                for row in session.scalars(select(AuditLogRow).order_by(AuditLogRow.id))
            ]


def superseded_ids_statement(today: date) -> Select[str | None]:
    """IDs of items replaced by a currently effective item readable by everyone who could read them.

    If the new version is more restricted than the old one, the old one stays visible, so nobody
    loses a valid policy they cannot replace with the new one.
    """
    new = aliased(ItemRow)
    old_acl = aliased(ItemAclRow)
    new_acl = aliased(ItemAclRow)
    new_principals = select(new_acl.principal).where(new_acl.item_id == new.item_id).correlate(new)
    uncovered = (
        select(old_acl.principal)
        .where(old_acl.item_id == new.supersedes, old_acl.principal.not_in(new_principals))
        .exists()
    )
    return select(new.supersedes).where(
        new.supersedes.is_not(None),
        new.effective_from <= today,
        or_(new.effective_to.is_(None), new.effective_to >= today),
        ~uncovered,
    )


def currently_effective(today: date) -> ColumnElement[bool]:
    return (ItemRow.effective_from <= today) & or_(
        ItemRow.effective_to.is_(None), ItemRow.effective_to >= today
    )


def _write_chunks(
    session: Session, item_id: str, content_version: int, chunks: list[Chunk]
) -> None:
    session.execute(delete(ChunkRow).where(ChunkRow.item_id == item_id))
    rows = []
    for chunk in chunks:
        if chunk.embedding is None or chunk.embedding_model is None:
            raise StoreError(f"{chunk.chunk_id}: chunk without embedding")
        if chunk.item_id != item_id or chunk.version != content_version:
            raise StoreError(f"{chunk.chunk_id}: chunk of another item or content version")
        rows.append(
            {
                "chunk_id": chunk.chunk_id,
                "item_id": item_id,
                "content_version": content_version,
                "ordinal": chunk.ordinal,
                "section_path": chunk.section_path,
                "header": chunk.header,
                "text": chunk.text,
                "language": chunk.language,
                "text_search_config": TEXT_SEARCH_CONFIGS[chunk.language],
                "flags": chunk.flags,
                "embedding": chunk.embedding,
                "embedding_model": chunk.embedding_model,
            }
        )
    if rows:
        session.execute(insert(ChunkRow), rows)


def _stored_item(row: ItemRow, acl: list[str]) -> StoredItem:
    """Validates the row on the way out, so a corrupted row fails here and not in a service."""
    columns = {column.key: getattr(row, column.key) for column in ItemRow.__table__.columns}
    return StoredItem.model_validate(columns | {"acl": acl})


def _groups_by_email(session: Session, emails: Iterable[str]) -> dict[str, list[str]]:
    groups: dict[str, list[str]] = defaultdict(list)
    for email, group in session.execute(
        select(MembershipRow.email, MembershipRow.group_name)
        .where(MembershipRow.email.in_(list(emails)))
        .order_by(MembershipRow.email, MembershipRow.group_name)
    ):
        groups[email].append(group)
    return groups


def _active_groups(employee: Employee) -> list[str]:
    return sorted(set(employee.groups)) if employee.active else []


def _principal_changed(row: PrincipalRow, employee: Employee) -> bool:
    return (row.name, row.country, row.employment_type, row.department, row.active) != (
        employee.name,
        employee.country,
        employee.employment_type,
        employee.department,
        employee.active,
    )
