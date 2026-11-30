"""Create the item_acl table: the principals allowed to read each item.

Revision ID: 0003
Revises: 0002
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "item_acl",
        sa.Column("item_id", sa.Text(), nullable=False),
        sa.Column("principal", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(
            ["item_id"], ["items.item_id"], name="fk_item_acl_item_id_items", ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("item_id", "principal", name="pk_item_acl"),
    )
    op.create_index("ix_item_acl_principal", "item_acl", ["principal"])


def downgrade() -> None:
    op.drop_index("ix_item_acl_principal", table_name="item_acl")
    op.drop_table("item_acl")
