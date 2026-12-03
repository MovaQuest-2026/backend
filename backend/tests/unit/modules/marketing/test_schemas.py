"""Validation of the public marketing event contract."""

import pytest
from pydantic import ValidationError

from src.modules.marketing.schemas import MarketingEventCreate


def _event(**overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "event_name": "first_phrase_repeated",
        "visitor_id": "visitor-1",
        "session_id": "session-1",
        "consent_granted": True,
    }
    payload.update(overrides)
    return payload


def test_marketing_event_strips_text_and_accepts_bounded_properties() -> None:
    event = MarketingEventCreate(
        **_event(
            utm_source=" reddit ",
            properties={"correct": True, "attempts": 2},
        )
    )

    assert event.utm_source == "reddit"
    assert event.properties == {"correct": True, "attempts": 2}


def test_unknown_event_name_is_rejected() -> None:
    with pytest.raises(ValidationError):
        MarketingEventCreate(**_event(event_name="made_up_event"))


def test_gap_reached_event_is_accepted() -> None:
    event = MarketingEventCreate(**_event(event_name="gap_reached"))

    assert event.event_name.value == "gap_reached"


def test_properties_cannot_be_unbounded() -> None:
    with pytest.raises(ValidationError, match="25 fields"):
        MarketingEventCreate(**_event(properties={str(index): index for index in range(26)}))
