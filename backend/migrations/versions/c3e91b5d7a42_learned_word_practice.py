"""Count repetitions and track the last practice of learned words.

Revision ID: c3e91b5d7a42
Revises: a12c8e7f4b6d
Create Date: 2026-11-29
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c3e91b5d7a42"
down_revision: str | Sequence[str] | None = "a12c8e7f4b6d"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "learned_words",
        sa.Column("practice_count", sa.Integer(), server_default="1", nullable=False),
    )
    op.add_column(
        "learned_words",
        sa.Column("last_practiced_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.execute("UPDATE learned_words SET last_practiced_at = learned_at")


def downgrade() -> None:
    op.drop_column("learned_words", "last_practiced_at")
    op.drop_column("learned_words", "practice_count")
