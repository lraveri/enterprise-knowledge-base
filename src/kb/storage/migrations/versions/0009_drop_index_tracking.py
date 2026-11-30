"""Drop the columns that tracked a separate search index.

Chunks now live in PostgreSQL and are written in the item's transaction, so there is no index
state to track, nothing to repair and no post-check to count.

Revision ID: 0009
Revises: 0008
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_column("items", "indexed_version")
    op.drop_column("items", "indexed_content_version")
    op.drop_column("sync_state", "repaired")
    op.drop_column("audit_log", "denied_count")
    op.execute("DELETE FROM sync_state WHERE source = 'index'")


def downgrade() -> None:
    op.add_column(
        "audit_log",
        sa.Column("denied_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
    )
    op.add_column(
        "sync_state",
        sa.Column("repaired", sa.Integer(), server_default=sa.text("0"), nullable=False),
    )
    op.add_column("items", sa.Column("indexed_content_version", sa.Integer(), nullable=True))
    op.add_column("items", sa.Column("indexed_version", sa.Integer(), nullable=True))
