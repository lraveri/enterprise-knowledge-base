"""Create the memberships table: the groups of each active employee.

Revision ID: 0005
Revises: 0004
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "memberships",
        sa.Column("email", sa.Text(), nullable=False),
        sa.Column("group_name", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(
            ["email"],
            ["principals.email"],
            name="fk_memberships_email_principals",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("email", "group_name", name="pk_memberships"),
    )


def downgrade() -> None:
    op.drop_table("memberships")
