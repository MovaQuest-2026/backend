"""SQLAdmin dashboard for first-party website marketing analytics."""

from sqladmin import BaseView, expose
from starlette.requests import Request

from ...infrastructure.database.session import local_session
from .service import get_marketing_overview


class MarketingAnalyticsAdmin(BaseView):
    """Render aggregate marketing statistics without exposing raw event mutation."""

    name = "Marketing Analytics"
    icon = "fa-solid fa-chart-line"
    category = "Analytics"
    category_icon = "fa-solid fa-chart-pie"

    @expose("/marketing-analytics", methods=["GET"], identity="marketing-analytics")
    async def dashboard(self, request: Request):
        """Render the dashboard for the selected period."""
        raw_days = request.query_params.get("days", "30")
        try:
            days = min(max(int(raw_days), 1), 365)
        except ValueError:
            days = 30

        include_internal = request.query_params.get("include_internal") == "true"
        async with local_session() as db:
            overview = await get_marketing_overview(days=days, include_internal=include_internal, db=db)
        return await self.templates.TemplateResponse(
            request,
            "marketing_analytics.html",
            {"title": self.name, "subtitle": "Website funnel, acquisition and retention", "overview": overview},
        )
