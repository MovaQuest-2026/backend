"""Validation schemas for website analytics events and dashboard responses."""

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field, field_validator

from ..common.schemas import EncodableText, refuse_oversized_json


class MarketingEventName(StrEnum):
    """The stable event vocabulary shared by the website and the admin dashboard."""

    LANDING_VIEW = "landing_view"
    FIRST_VIDEO_START = "first_video_start"
    GAP_REACHED = "gap_reached"
    MIC_PERMISSION_REQUESTED = "mic_permission_requested"
    MIC_PERMISSION_GRANTED = "mic_permission_granted"
    MIC_PERMISSION_DENIED = "mic_permission_denied"
    FIRST_PHRASE_REPEATED = "first_phrase_repeated"
    PHRASE_RESULT = "phrase_result"
    VIDEOS_WATCHED_5 = "videos_watched_5"
    SILENT_MODE_USED = "silent_mode_used"
    SESSION_END = "session_end"
    SIGNUP_COMPLETED = "signup_completed"
    FEEDBACK_SUBMITTED = "feedback_submitted"
    PAYWALL_VIEWED = "paywall_viewed"
    PURCHASE_CLICK = "purchase_click"


class MarketingEventCreate(EncodableText):
    """A bounded, consent-gated event accepted from the website."""

    event_name: MarketingEventName
    visitor_id: str = Field(min_length=1, max_length=128)
    session_id: str = Field(min_length=1, max_length=128)
    client_event_id: str | None = Field(default=None, min_length=1, max_length=128)
    page_path: str | None = Field(default=None, max_length=512)
    referrer_url: str | None = Field(default=None, max_length=2048)
    utm_source: str | None = Field(default=None, max_length=128)
    utm_medium: str | None = Field(default=None, max_length=128)
    utm_campaign: str | None = Field(default=None, max_length=128)
    utm_content: str | None = Field(default=None, max_length=128)
    device_type: str | None = Field(default=None, max_length=64)
    browser: str | None = Field(default=None, max_length=64)
    country: str | None = Field(default=None, max_length=64)
    ui_language: str | None = Field(default=None, max_length=16)
    in_app_browser: bool = False
    is_internal: bool = False
    consent_granted: bool = False
    properties: dict[str, str | int | float | bool | None] = Field(default_factory=dict)

    @field_validator(
        "visitor_id",
        "session_id",
        "client_event_id",
        "page_path",
        "referrer_url",
        "utm_source",
        "utm_medium",
        "utm_campaign",
        "utm_content",
        "device_type",
        "browser",
        "country",
        "ui_language",
        mode="before",
    )
    @classmethod
    def strip_text(cls, value: Any) -> Any:
        """Normalize client text while preserving omitted optional values."""
        return value.strip() if isinstance(value, str) else value

    @field_validator("properties")
    @classmethod
    def validate_properties(
        cls, value: dict[str, str | int | float | bool | None]
    ) -> dict[str, str | int | float | bool | None]:
        """Keep event properties small and free from unbounded payload growth."""
        if len(value) > 25:
            raise ValueError("properties cannot contain more than 25 fields")

        refuse_oversized_json("properties", value)
        for key, item in value.items():
            if len(key) > 64:
                raise ValueError("property names cannot be longer than 64 characters")
            if isinstance(item, str) and len(item) > 256:
                raise ValueError("property text cannot be longer than 256 characters")

        return value


class MarketingOverview(BaseModel):
    """The aggregate payload rendered by the marketing admin page."""

    start_date: str
    end_date: str
    days: int
    include_internal: bool
    total_events: int
    unique_visitors: int
    unique_sessions: int
    landing_views: int
    activated_sessions: int
    signups: int
    activation_rate: float
    top_events: list[dict[str, Any]]
    source_performance: list[dict[str, Any]]
    daily_events: list[dict[str, Any]]
    retention: dict[str, Any]
