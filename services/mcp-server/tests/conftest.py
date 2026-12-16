import os
import subprocess
import sys
from collections.abc import Callable, Iterator
from typing import Any

import pytest
from playwright.sync_api import APIRequestContext, Playwright

from api_proxy import ApiProxy
from company import Company
from test_support.plugin import ROOT
from test_support.servers import free_port, run_server

TODAY = "2026-12-16"


@pytest.fixture(scope="session")
def proxy_server(knowledge_api_url: str) -> Iterator[ApiProxy]:
    proxy = ApiProxy(knowledge_api_url)
    yield proxy
    proxy.stop()


@pytest.fixture
def proxy(proxy_server: ApiProxy) -> Iterator[ApiProxy]:
    proxy_server.reset()
    yield proxy_server
    proxy_server.reset()


@pytest.fixture(scope="session")
def mcp_url(proxy_server: ApiProxy) -> Iterator[str]:
    port = free_port()
    command = [sys.executable, "-m", "uvicorn", "mcp_server.main:create_app", "--factory"]
    env = {"KNOWLEDGE_API_URL": proxy_server.url, "CURRENT_DATE": TODAY}
    with run_server(
        [*command, "--port", str(port)], env, f"http://127.0.0.1:{port}", "/mcp", ROOT
    ) as url:
        yield url


@pytest.fixture
def mcp(mcp_url: str, playwright: Playwright) -> Iterator[APIRequestContext]:
    context = playwright.request.new_context(
        base_url=mcp_url, extra_http_headers={"Accept": "application/json, text/event-stream"}
    )
    yield context
    context.dispose()


@pytest.fixture
def request_mcp(mcp: APIRequestContext) -> Callable[..., dict]:
    """Send an MCP message and return its result."""

    def send(method: str, **params: Any) -> dict:
        body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
        response = mcp.post("/mcp", data=body)
        assert response.status == 200, response.text()
        return response.json()["result"]

    return send


@pytest.fixture
def run(request_mcp: Callable[..., dict], company: Company) -> Callable[..., dict]:
    """Execute an action that must work, and return its result."""

    def execute(tool: str, **arguments: str) -> dict:
        result = request_mcp("tools/call", name=tool, arguments=arguments)
        assert not result["isError"], result["content"]
        return result["structuredContent"]

    return execute


@pytest.fixture
def run_failing(request_mcp: Callable[..., dict], company: Company) -> Callable[..., str]:
    """Execute an action that must fail, and return the error that the agent reads."""

    def execute(tool: str, **arguments: str) -> str:
        result = request_mcp("tools/call", name=tool, arguments=arguments)
        assert result["isError"], result
        return result["content"][0]["text"]

    return execute


@pytest.fixture
def seed(knowledge_api_url: str, empty_databases: None) -> Callable[[], None]:
    def load() -> None:
        subprocess.run(
            [sys.executable, ROOT / "scripts" / "seed.py"],
            env=os.environ | {"KNOWLEDGE_API_URL": knowledge_api_url},
            check=True,
            capture_output=True,
        )

    return load


@pytest.fixture
def company(
    seed: Callable[[], None], knowledge_api_url: str, playwright: Playwright, proxy: ApiProxy
) -> Iterator[Company]:
    """The sample data, read and changed directly in the Knowledge API."""
    seed()
    context = playwright.request.new_context(base_url=knowledge_api_url)
    yield Company(context)
    context.dispose()
