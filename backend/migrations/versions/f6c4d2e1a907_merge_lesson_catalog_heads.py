"""Merge the lesson catalog and learned-word practice migration branches.

Revision ID: f6c4d2e1a907
Revises: b8c4d2e6f901, c3e91b5d7a42
Create Date: 2026-11-30
"""

from collections.abc import Sequence

revision: str = "f6c4d2e1a907"
down_revision: tuple[str, str] = ("b8c4d2e6f901", "c3e91b5d7a42")
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Merge already-applied independent branches without changing schema."""


def downgrade() -> None:
    """Re-expose both parent branches on downgrade."""
