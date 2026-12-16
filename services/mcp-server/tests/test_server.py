import asyncio
from concurrent.futures import ThreadPoolExecutor

from langchain_mcp_adapters.client import MultiServerMCPClient


def test_lists_only_the_actions_with_their_schemas(request_mcp):
    tools = {tool["name"]: tool for tool in request_mcp("tools/list")["tools"]}

    assert {name: tool["inputSchema"]["required"] for name, tool in tools.items()} == {
        "assign_contractor": ["contractor", "project"],
        "update_project_status": ["project", "status"],
        "report_incident": ["project", "description", "severity"],
    }
    for tool in tools.values():
        assert tool["description"]
        assert tool["outputSchema"]
        assert tool["annotations"]["readOnlyHint"] is False
    status = tools["update_project_status"]["inputSchema"]["properties"]["status"]
    assert status["enum"] == ["planned", "active", "on_hold", "completed"]
    repeatable = {name for name, tool in tools.items() if tool["annotations"]["idempotentHint"]}
    assert repeatable == {"assign_contractor", "update_project_status"}


def test_rejects_requests_from_other_websites(mcp):
    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}

    assert mcp.post("/mcp", data=body, headers={"Origin": "http://evil.example"}).status == 403
    assert mcp.post("/mcp", data=body, headers={"Host": "evil.example"}).status == 421


def test_langchain_discovers_and_calls_the_tools(mcp_url, company):
    """The main agent will connect in this way."""

    async def use_tools() -> tuple[set[str], str, str]:
        client = MultiServerMCPClient({"actions": {"transport": "http", "url": f"{mcp_url}/mcp"}})
        tools = {tool.name: tool for tool in await client.get_tools()}
        assign = tools["assign_contractor"]
        done = await assign.ainvoke({"contractor": "Emma Wilson", "project": "Harbor Bridge"})
        rejected = await assign.ainvoke({"contractor": "Ana Torres", "project": "Harbor Bridge"})
        return set(tools), str(done), str(rejected)

    # Playwright already runs an event loop in this thread.
    with ThreadPoolExecutor() as pool:
        names, done, rejected = pool.submit(asyncio.run, use_tools()).result()

    assert names == {"assign_contractor", "update_project_status", "report_incident"}
    assert "Emma Wilson" in done
    assert "not available" in rejected
    assert company.projects_of("Emma Wilson") == {"Harbor Bridge"}


def test_unexpected_errors_hide_their_details(run_failing, proxy):
    proxy.replies["GET"] = b'{"unexpected": "private detail"}'

    error = run_failing("assign_contractor", contractor="Emma Wilson", project="Harbor Bridge")

    assert error == "Error calling tool 'assign_contractor'"
