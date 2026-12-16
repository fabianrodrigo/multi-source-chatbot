"""Run with: uv run --package mcp-server uvicorn mcp_server.main:create_app --factory --port 8002"""

from asyncio import Lock
from typing import Any

from fastmcp import FastMCP
from fastmcp.server.middleware import CallNext, Middleware, MiddlewareContext
from starlette.applications import Starlette

from mcp_server.clients.knowledge_api import KnowledgeApi
from mcp_server.config import Settings
from mcp_server.tools import assign_contractor, report_incident, update_project_status


class OneActionAtATime(Middleware):
    """Avoids that another action changes the facts between checking the rules and writing."""

    def __init__(self) -> None:
        self._lock = Lock()

    async def on_call_tool(
        self, context: MiddlewareContext[Any], call_next: CallNext[Any, Any]
    ) -> Any:
        async with self._lock:
            return await call_next(context)


def create_app(settings: Settings | None = None) -> Starlette:
    settings = settings or Settings()
    api = KnowledgeApi(settings.knowledge_api_url)
    mcp = FastMCP("contractor-actions", mask_error_details=True, middleware=[OneActionAtATime()])

    assign_contractor.register(mcp, api, settings.today)
    update_project_status.register(mcp, api)
    report_incident.register(mcp, api, settings.today)

    # Without sessions and with JSON responses, each call is a normal HTTP request.
    return mcp.http_app(stateless_http=True, json_response=True, host_origin_protection=True)
