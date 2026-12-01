"""Unit coverage for consent-gated event ingestion."""

import pytest

from src.modules.marketing.schemas import MarketingEventCreate
from src.modules.marketing.service import record_event


class FakeDatabase:
    def __init__(self) -> None:
        self.rows: list[object] = []
        self.commits = 0

    def add(self, row: object) -> None:
        self.rows.append(row)

    async def commit(self) -> None:
        self.commits += 1

    async def scalar(self, _statement: object) -> None:
        return None

    async def rollback(self) -> None:
        raise AssertionError("rollback should not be needed in this test")


@pytest.mark.asyncio
async def test_event_without_consent_is_discarded() -> None:
    db = FakeDatabase()
    event = MarketingEventCreate(
        event_name="landing_view",
        visitor_id="visitor-1",
        session_id="session-1",
    )

    stored = await record_event(event, user_id=None, db=db)

    assert stored is False
    assert db.rows == []
    assert db.commits == 0


@pytest.mark.asyncio
async def test_consented_event_is_persisted_with_authenticated_user() -> None:
    db = FakeDatabase()
    event = MarketingEventCreate(
        event_name="signup_completed",
        visitor_id="visitor-1",
        session_id="session-1",
        consent_granted=True,
        utm_source="threads",
    )

    stored = await record_event(event, user_id=42, db=db)

    assert stored is True
    assert db.commits == 1
    row = db.rows[0]
    assert row.event_name == "signup_completed"
    assert row.user_id == 42
    assert row.utm_source == "threads"
