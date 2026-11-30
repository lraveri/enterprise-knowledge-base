"""PostgreSQL chunk search: full-text search and pgvector similarity (system-design.md C6).

Both queries filter inside the same SQL statement on the caller's current principals, read from
`item_acl`, and on the validity of the item. ACLs are not copied onto chunks, so a permission or
membership change is visible to the next query with no chunk rewritten.
"""

from dataclasses import dataclass, field
from datetime import date

from sqlalchemy import Float, Select, Text, cast, func, literal, select
from sqlalchemy.dialects.postgresql import TSQUERY
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.sql.elements import ColumnElement

from kb.errors import StoreError
from kb.models import ItemId, PrincipalId
from kb.storage.models import (
    LANGUAGE_NEUTRAL_CONFIG,
    TEXT_SEARCH_CONFIGS,
    ChunkRow,
    ItemAclRow,
    ItemRow,
)
from kb.storage.repositories import currently_effective, superseded_ids_statement


@dataclass(frozen=True, slots=True)
class ChunkFilter:
    """Restricts a search to chunks the principals may read and, unless history is asked, to
    currently effective, non-superseded policies."""

    principals: list[PrincipalId]
    today: date
    include_history: bool = False


@dataclass(frozen=True, slots=True)
class ChunkHit:
    chunk_id: str
    item_id: ItemId
    score: float
    section_path: list[str]
    text: str
    flags: list[str] = field(default_factory=list)


HNSW_EF_SEARCH = 100

type HitQuery = Select[str, str, list[str], str, list[str], float]


def any_word_query(query: str) -> ColumnElement[str]:
    """Matches chunks containing any of the query's words, stemmed for every supported language
    and unstemmed.

    `plainto_tsquery` requires all words; turning its AND into OR gives the recall of a BM25
    match query, and the ranking rewards chunks that contain more of them.
    """
    parts: list[ColumnElement[str]] = [
        cast(
            func.replace(cast(func.plainto_tsquery(config, query), Text), "&", "|"),
            TSQUERY,
        )
        for config in sorted({*TEXT_SEARCH_CONFIGS.values(), LANGUAGE_NEUTRAL_CONFIG})
    ]
    combined = parts[0]
    for part in parts[1:]:
        combined = combined.op("||")(part)
    return combined


class ChunkSearch:
    def __init__(self, sessions: sessionmaker[Session]) -> None:
        self._sessions = sessions

    def search_lexical(self, query: str, chunk_filter: ChunkFilter, size: int) -> list[ChunkHit]:
        if not chunk_filter.principals:
            return []
        tsquery = any_word_query(query)
        rank = func.ts_rank_cd(ChunkRow.search_vector, tsquery, type_=Float)
        statement = (
            self._select(rank)
            .where(*self._conditions(chunk_filter), ChunkRow.search_vector.op("@@")(tsquery))
            .order_by(rank.desc(), ChunkRow.chunk_id)
            .limit(size)
        )
        return self._run(statement)

    def search_vector(
        self, vector: list[float], chunk_filter: ChunkFilter, size: int
    ) -> list[ChunkHit]:
        if not chunk_filter.principals:
            return []
        distance = ChunkRow.embedding.cosine_distance(vector)
        statement = (
            self._select(literal(1.0, Float) - distance)
            .where(*self._conditions(chunk_filter))
            .order_by(distance)
            .limit(size)
        )
        return self._run(statement, iterative=True)

    def _select(self, score: ColumnElement[float]) -> HitQuery:
        return select(
            ChunkRow.chunk_id,
            ChunkRow.item_id,
            ChunkRow.section_path,
            ChunkRow.text,
            ChunkRow.flags,
            score,
        ).join(ItemRow, ItemRow.item_id == ChunkRow.item_id)

    def _conditions(self, chunk_filter: ChunkFilter) -> list[ColumnElement[bool]]:
        readable = (
            select(ItemAclRow.item_id)
            .where(
                ItemAclRow.item_id == ChunkRow.item_id,
                ItemAclRow.principal.in_(chunk_filter.principals),
            )
            .exists()
        )
        if chunk_filter.include_history:
            return [readable]
        return [
            readable,
            currently_effective(chunk_filter.today),
            ChunkRow.item_id.not_in(superseded_ids_statement(chunk_filter.today)),
        ]

    def _run(self, statement: HitQuery, *, iterative: bool = False) -> list[ChunkHit]:
        """Runs one query; vector queries let HNSW keep scanning until enough rows pass the filter."""
        try:
            with self._sessions.begin() as session:
                if iterative:
                    session.execute(
                        select(func.set_config("hnsw.iterative_scan", "relaxed_order", True))
                    )
                    session.execute(
                        select(func.set_config("hnsw.ef_search", str(HNSW_EF_SEARCH), True))
                    )
                rows = session.execute(statement).all()
        except SQLAlchemyError as error:
            raise StoreError(f"chunk search failed: {error}") from error
        hits = [
            ChunkHit(
                chunk_id=chunk_id,
                item_id=ItemId(item_id),
                score=float(score),
                section_path=list(section_path),
                text=text,
                flags=list(flags),
            )
            for chunk_id, item_id, section_path, text, flags, score in rows
        ]
        if iterative:
            hits.sort(key=lambda hit: (-hit.score, hit.chunk_id))
        return hits
