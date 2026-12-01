"""Website marketing event collection API."""

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.modules.marketing.models import MarketingEvent

pytestmark = pytest.mark.asyncio


def _payload(**overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "event_name": "landing_view",
        "visitor_id": "visitor-1",
        "session_id": "session-1",
        "utm_source": "reddit",
        "utm_medium": "organic",
        "consent_granted": True,
    }
    payload.update(overrides)
    return payload


async def test_event_requires_consent_and_persists_utm(client: AsyncClient, db_session: AsyncSession) -> None:
    refused = await client.post("/api/v1/marketing/events", json=_payload(consent_granted=False))
    assert refused.status_code == 204

    stored = await client.post("/api/v1/marketing/events", json=_payload())
    assert stored.status_code == 204

    count = await db_session.scalar(select(func.count(MarketingEvent.id)))
    event = await db_session.scalar(select(MarketingEvent))
    assert count == 1
    assert event is not None
    assert event.utm_source == "reddit"


async def test_first_touch_utm_is_carried_to_later_events(client: AsyncClient, db_session: AsyncSession) -> None:
    first = await client.post("/api/v1/marketing/events", json=_payload())
    later = await client.post(
        "/api/v1/marketing/events",
        json=_payload(event_name="first_phrase_repeated", session_id="session-2", utm_source=None, utm_medium=None),
    )

    assert first.status_code == later.status_code == 204
    activation = await db_session.scalar(
        select(MarketingEvent).where(MarketingEvent.event_name == "first_phrase_repeated")
    )
    assert activation is not None
    assert activation.utm_source == "reddit"
