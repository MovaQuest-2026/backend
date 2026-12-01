"""Public event ingestion and protected marketing overview endpoints."""

from typing import Any

from fastapi import APIRouter, Query, Response, status

from ...infrastructure.auth.deps import CurrentSuperUserDep, OptionalUserDep
from ...infrastructure.dependencies import AsyncSessionDep
from .schemas import MarketingEventCreate, MarketingOverview
from .service import get_marketing_overview, record_event

router = APIRouter(tags=["Marketing Analytics"])


@router.post("/events", status_code=status.HTTP_204_NO_CONTENT, summary="Record a marketing analytics event")
async def collect_event(
    payload: MarketingEventCreate,
    current_user: OptionalUserDep,
    db: AsyncSessionDep,
) -> Response:
    """Store a consented website event without exposing analytics data publicly."""
    user_id = current_user.get("id") if current_user is not None else None
    await record_event(payload, user_id, db)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/admin/overview",
    response_model=MarketingOverview,
    summary="Get website marketing analytics",
)
async def marketing_overview(
    _current_superuser: CurrentSuperUserDep,
    db: AsyncSessionDep,
    days: int = Query(30, ge=1, le=365),
    include_internal: bool = Query(False),
) -> dict[str, Any]:
    """Return aggregate website marketing statistics for a superuser."""
    return await get_marketing_overview(days=days, include_internal=include_internal, db=db)
