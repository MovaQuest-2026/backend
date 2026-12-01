"""Database rows for first-party marketing and product analytics events."""

from typing import Any

from sqlalchemy import JSON, Boolean, ForeignKey, Index, Integer, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from ...infrastructure.database.models import TimestampMixin
from ...infrastructure.database.session import Base

EVENT_PROPERTIES = JSON().with_variant(JSONB(), "postgresql")


class MarketingEvent(Base, TimestampMixin):
    """An analytics event sent by the website after analytics consent."""

    __tablename__ = "marketing_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True, init=False)
    event_name: Mapped[str] = mapped_column(String(64), nullable=False)
    visitor_id: Mapped[str] = mapped_column(String(128), nullable=False)
    session_id: Mapped[str] = mapped_column(String(128), nullable=False)
    client_event_id: Mapped[str | None] = mapped_column(String(128), default=None, nullable=True)
    user_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("user.id", ondelete="SET NULL"),
        default=None,
        nullable=True,
    )
    page_path: Mapped[str | None] = mapped_column(String(512), default=None, nullable=True)
    referrer_url: Mapped[str | None] = mapped_column(String(2048), default=None, nullable=True)
    utm_source: Mapped[str | None] = mapped_column(String(128), default=None, nullable=True)
    utm_medium: Mapped[str | None] = mapped_column(String(128), default=None, nullable=True)
    utm_campaign: Mapped[str | None] = mapped_column(String(128), default=None, nullable=True)
    utm_content: Mapped[str | None] = mapped_column(String(128), default=None, nullable=True)
    device_type: Mapped[str | None] = mapped_column(String(64), default=None, nullable=True)
    browser: Mapped[str | None] = mapped_column(String(64), default=None, nullable=True)
    country: Mapped[str | None] = mapped_column(String(64), default=None, nullable=True)
    ui_language: Mapped[str | None] = mapped_column(String(16), default=None, nullable=True)
    in_app_browser: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_internal: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    properties: Mapped[dict[str, Any]] = mapped_column(EVENT_PROPERTIES, default_factory=dict, nullable=False)

    __table_args__ = (
        UniqueConstraint("client_event_id", name="uq_marketing_events_client_event_id"),
        Index("ix_marketing_events_created", "created_at", "id"),
        Index("ix_marketing_events_name_created", "event_name", "created_at"),
        Index("ix_marketing_events_visitor_created", "visitor_id", "created_at"),
        Index("ix_marketing_events_session_created", "session_id", "created_at"),
        Index("ix_marketing_events_source_created", "utm_source", "created_at"),
    )
