"""First-party event ingestion and aggregate marketing statistics."""

from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlalchemy import case, distinct, func, select
from sqlalchemy.exc import IntegrityError

from ...infrastructure.database.session import local_session
from .models import MarketingEvent
from .schemas import MarketingEventCreate, MarketingEventName


def _window(days: int) -> tuple[datetime, datetime]:
    """Return a half-open UTC window ending now."""
    end = datetime.now(UTC)
    return end - timedelta(days=days), end


def _conditions(start: datetime, end: datetime, include_internal: bool) -> list[Any]:
    conditions: list[Any] = [MarketingEvent.created_at >= start, MarketingEvent.created_at < end]
    if not include_internal:
        conditions.append(MarketingEvent.is_internal.is_(False))
    return conditions


async def record_event(event: MarketingEventCreate, user_id: int | None, db: Any) -> bool:
    """Persist one consented event, returning false for duplicate client ids."""
    if not event.consent_granted:
        return False

    first_touch = await db.scalar(
        select(MarketingEvent)
        .where(MarketingEvent.visitor_id == event.visitor_id)
        .order_by(MarketingEvent.created_at, MarketingEvent.id)
        .limit(1)
    )

    row = MarketingEvent(
        event_name=event.event_name.value,
        client_event_id=event.client_event_id,
        visitor_id=event.visitor_id,
        session_id=event.session_id,
        user_id=user_id,
        page_path=event.page_path,
        referrer_url=event.referrer_url,
        utm_source=event.utm_source or getattr(first_touch, "utm_source", None),
        utm_medium=event.utm_medium or getattr(first_touch, "utm_medium", None),
        utm_campaign=event.utm_campaign or getattr(first_touch, "utm_campaign", None),
        utm_content=event.utm_content or getattr(first_touch, "utm_content", None),
        device_type=event.device_type,
        browser=event.browser,
        country=event.country,
        ui_language=event.ui_language,
        in_app_browser=event.in_app_browser,
        is_internal=event.is_internal,
        properties=event.properties,
    )

    db.add(row)
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()
        return False

    return True


def _as_date(value: Any) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return date.fromisoformat(str(value))


async def _retention(
    db: Any,
    start: datetime,
    end: datetime,
    include_internal: bool,
) -> dict[str, Any]:
    """Calculate exact D1/D7 retention for visitors with a stable visitor id."""
    retention_end = end + timedelta(days=7)
    conditions = _conditions(start, retention_end, include_internal)

    result = await db.execute(
        select(MarketingEvent.visitor_id, func.date(MarketingEvent.created_at).label("event_day"))
        .where(*conditions)
        .distinct()
    )
    rows = result.all()

    visitor_days: dict[str, set[date]] = {}
    for visitor_id, event_day in rows:
        visitor_days.setdefault(visitor_id, set()).add(_as_date(event_day))

    start_day = start.date()
    end_day = end.date()
    cohorts: dict[date, list[set[date]]] = {}
    for days in visitor_days.values():
        first_day = min(days)
        if start_day <= first_day <= end_day:
            cohorts.setdefault(first_day, []).append(days)

    d1_eligible = [days for cohort_day, visitors in cohorts.items() for days in visitors if cohort_day < end_day]
    d7_eligible = [
        days
        for cohort_day, visitors in cohorts.items()
        for days in visitors
        if cohort_day + timedelta(days=7) <= end_day
    ]
    d1_returned = [days for days in d1_eligible if min(days) + timedelta(days=1) in days]
    d7_returned = [days for days in d7_eligible if min(days) + timedelta(days=7) in days]

    cohort_rows = []
    for cohort_day in sorted(cohorts):
        visitors = cohorts[cohort_day]
        eligible_d1 = [days for days in visitors if cohort_day < end_day]
        eligible_d7 = [days for days in visitors if cohort_day + timedelta(days=7) <= end_day]
        cohort_rows.append(
            {
                "date": cohort_day.isoformat(),
                "new_visitors": len(visitors),
                "d1_rate": _rate(sum(cohort_day + timedelta(days=1) in days for days in eligible_d1), len(eligible_d1)),
                "d7_rate": _rate(sum(cohort_day + timedelta(days=7) in days for days in eligible_d7), len(eligible_d7)),
            }
        )

    return {
        "d1_rate": _rate(len(d1_returned), len(d1_eligible)),
        "d7_rate": _rate(len(d7_returned), len(d7_eligible)),
        "d1_eligible": len(d1_eligible),
        "d7_eligible": len(d7_eligible),
        "cohorts": cohort_rows,
    }


def _rate(numerator: int, denominator: int) -> float:
    return round(numerator / denominator * 100, 2) if denominator else 0.0


async def _build_marketing_overview(db: Any, days: int, include_internal: bool) -> dict[str, Any]:
    """Build the admin dashboard aggregates for the selected period."""
    start, end = _window(days)
    conditions = _conditions(start, end, include_internal)
    landing = MarketingEventName.LANDING_VIEW.value
    activation = MarketingEventName.FIRST_PHRASE_REPEATED.value
    signup = MarketingEventName.SIGNUP_COMPLETED.value

    landing_session = case((MarketingEvent.event_name == landing, MarketingEvent.session_id), else_=None)
    activation_session = case((MarketingEvent.event_name == activation, MarketingEvent.session_id), else_=None)
    signup_count = case((MarketingEvent.event_name == signup, MarketingEvent.id), else_=None)

    total_events = int(await db.scalar(select(func.count(MarketingEvent.id)).where(*conditions)) or 0)
    unique_visitors = int(await db.scalar(select(func.count(distinct(MarketingEvent.visitor_id))).where(*conditions)) or 0)
    unique_sessions = int(await db.scalar(select(func.count(distinct(MarketingEvent.session_id))).where(*conditions)) or 0)
    landing_views = int(await db.scalar(select(func.count(distinct(landing_session))).where(*conditions)) or 0)
    activated_sessions = int(await db.scalar(select(func.count(distinct(activation_session))).where(*conditions)) or 0)
    signups = int(await db.scalar(select(func.count(signup_count)).where(*conditions)) or 0)

    top_events_result = await db.execute(
        select(MarketingEvent.event_name, func.count(MarketingEvent.id).label("events"))
        .where(*conditions)
        .group_by(MarketingEvent.event_name)
        .order_by(func.count(MarketingEvent.id).desc())
        .limit(20)
    )
    top_events = [{"event_name": row.event_name, "events": int(row.events)} for row in top_events_result.all()]

    source_visits = case((MarketingEvent.event_name == landing, MarketingEvent.session_id), else_=None)
    source_activations = case((MarketingEvent.event_name == activation, MarketingEvent.session_id), else_=None)
    source_signups = case((MarketingEvent.event_name == signup, MarketingEvent.id), else_=None)
    source_result = await db.execute(
        select(
            func.coalesce(MarketingEvent.utm_source, "(direct)").label("source"),
            func.coalesce(MarketingEvent.utm_medium, "(none)").label("medium"),
            func.coalesce(MarketingEvent.utm_campaign, "(none)").label("campaign"),
            func.count(distinct(source_visits)).label("visits"),
            func.count(distinct(source_activations)).label("activated"),
            func.count(source_signups).label("signups"),
        )
        .where(*conditions)
        .group_by(MarketingEvent.utm_source, MarketingEvent.utm_medium, MarketingEvent.utm_campaign)
        .order_by(func.count(distinct(source_visits)).desc())
        .limit(100)
    )
    source_performance = [
        {
            "source": row.source,
            "medium": row.medium,
            "campaign": row.campaign,
            "visits": int(row.visits),
            "activated": int(row.activated),
            "signups": int(row.signups),
            "activation_rate": _rate(int(row.activated), int(row.visits)),
        }
        for row in source_result.all()
    ]

    daily_result = await db.execute(
        select(func.date(MarketingEvent.created_at).label("event_day"), func.count(MarketingEvent.id).label("events"))
        .where(*conditions)
        .group_by(func.date(MarketingEvent.created_at))
        .order_by(func.date(MarketingEvent.created_at))
    )
    daily_events = [{"date": str(row.event_day), "events": int(row.events)} for row in daily_result.all()]

    return {
        "start_date": start.date().isoformat(),
        "end_date": end.date().isoformat(),
        "days": days,
        "include_internal": include_internal,
        "total_events": total_events,
        "unique_visitors": unique_visitors,
        "unique_sessions": unique_sessions,
        "landing_views": landing_views,
        "activated_sessions": activated_sessions,
        "signups": signups,
        "activation_rate": _rate(activated_sessions, landing_views),
        "top_events": top_events,
        "source_performance": source_performance,
        "daily_events": daily_events,
        "retention": await _retention(db, start, end, include_internal),
    }


async def get_marketing_overview(
    days: int = 30,
    include_internal: bool = False,
    db: Any | None = None,
) -> dict[str, Any]:
    """Build the dashboard using a request session or the local admin session."""
    if db is not None:
        return await _build_marketing_overview(db, days, include_internal)

    async with local_session() as local_db:
        return await _build_marketing_overview(local_db, days, include_internal)
