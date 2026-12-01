"""Store consented first-party website marketing events.

Revision ID: 9d3e5a7c1b2f
Revises: f6c4d2e1a907
Create Date: 2026-12-01
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "9d3e5a7c1b2f"
down_revision: str | Sequence[str] | None = "f6c4d2e1a907"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "marketing_events",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("event_name", sa.String(length=64), nullable=False),
        sa.Column("client_event_id", sa.String(length=128), nullable=True),
        sa.Column("visitor_id", sa.String(length=128), nullable=False),
        sa.Column("session_id", sa.String(length=128), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column("page_path", sa.String(length=512), nullable=True),
        sa.Column("referrer_url", sa.String(length=2048), nullable=True),
        sa.Column("utm_source", sa.String(length=128), nullable=True),
        sa.Column("utm_medium", sa.String(length=128), nullable=True),
        sa.Column("utm_campaign", sa.String(length=128), nullable=True),
        sa.Column("utm_content", sa.String(length=128), nullable=True),
        sa.Column("device_type", sa.String(length=64), nullable=True),
        sa.Column("browser", sa.String(length=64), nullable=True),
        sa.Column("country", sa.String(length=64), nullable=True),
        sa.Column("ui_language", sa.String(length=16), nullable=True),
        sa.Column("in_app_browser", sa.Boolean(), nullable=False),
        sa.Column("is_internal", sa.Boolean(), nullable=False),
        sa.Column("properties", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["user_id"], ["user.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("client_event_id", name="uq_marketing_events_client_event_id"),
    )
    op.create_index("ix_marketing_events_created", "marketing_events", ["created_at", "id"], unique=False)
    op.create_index("ix_marketing_events_name_created", "marketing_events", ["event_name", "created_at"], unique=False)
    op.create_index("ix_marketing_events_visitor_created", "marketing_events", ["visitor_id", "created_at"], unique=False)
    op.create_index("ix_marketing_events_session_created", "marketing_events", ["session_id", "created_at"], unique=False)
    op.create_index("ix_marketing_events_source_created", "marketing_events", ["utm_source", "created_at"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_marketing_events_source_created", table_name="marketing_events")
    op.drop_index("ix_marketing_events_session_created", table_name="marketing_events")
    op.drop_index("ix_marketing_events_visitor_created", table_name="marketing_events")
    op.drop_index("ix_marketing_events_name_created", table_name="marketing_events")
    op.drop_index("ix_marketing_events_created", table_name="marketing_events")
    op.drop_table("marketing_events")
