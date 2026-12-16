import json
import os
import subprocess
import sys
from collections.abc import Callable, Iterator

import pytest
from playwright.sync_api import APIRequestContext, Playwright

from test_support.fake_ollama import FakeOllama, Message
from test_support.plugin import ROOT
from test_support.servers import free_port, run_server

# The expected answers depend on which certifications are valid on this day.
TODAY = "2026-12-16"


@pytest.fixture(scope="session")
def agent_env(service_env: dict[str, str]) -> dict[str, str]:
    return service_env | {"CURRENT_DATE": TODAY, "LANGGRAPH_CLI_NO_ANALYTICS": "1"}


@pytest.fixture(scope="session")
def agent_url(agent_env: dict[str, str]) -> Iterator[str]:
    port = free_port()
    command = [sys.executable, "-m", "langgraph_cli", "dev", "--no-browser", "--no-reload"]
    with run_server(
        [*command, "--port", str(port)],
        agent_env,
        f"http://127.0.0.1:{port}",
        "/ok",
        ROOT / "services" / "agent",
    ) as url:
        yield url


@pytest.fixture
def api(agent_url: str, playwright: Playwright) -> Iterator[APIRequestContext]:
    context = playwright.request.new_context(base_url=agent_url, timeout=600_000)
    yield context
    context.dispose()


@pytest.fixture
def ask(api: APIRequestContext) -> Callable[[str], dict]:
    """Ask a question over HTTP, as the chat UI will do."""

    def run(question: str) -> dict:
        response = api.post(
            "/runs/wait", data={"assistant_id": "informational", "input": {"question": question}}
        )
        assert response.status == 200, response.text()
        return response.json()

    return run


@pytest.fixture
def sample_data(empty_databases: None, knowledge_api_url: str) -> None:
    subprocess.run(
        [sys.executable, ROOT / "scripts" / "seed.py"],
        env=os.environ | {"KNOWLEDGE_API_URL": knowledge_api_url},
        check=True,
        capture_output=True,
    )


class Script:
    """Decides what the imitated model replies, and shows what it received."""

    INCOMPLETE = "incomplete"  # Makes the model reply with unfinished JSON

    def __init__(self, ollama: FakeOllama) -> None:
        self.queries = ["RETURN null AS nothing LIMIT 0"]
        self.answer = "Imitated answer [1]."
        self.ollama = ollama
        ollama.answer = self._reply

    def _reply(self, messages: list[Message]) -> str:
        if not _writes_query(messages):
            return self._json({"checks": [], "answer": self.answer}, self.answer)
        query = self.queries.pop(0) if len(self.queries) > 1 else self.queries[0]
        return self._json({"query": query}, query)

    def _json(self, reply: dict, text: str) -> str:
        content = json.dumps(reply)
        return content[:-5] if text == self.INCOMPLETE else content

    @property
    def query_requests(self) -> list[list[Message]]:
        return [messages for messages in self.ollama.chats if _writes_query(messages)]

    @property
    def answer_prompt(self) -> str:
        """The sources and question that the model received to write the answer."""
        [messages] = [messages for messages in self.ollama.chats if not _writes_query(messages)]
        return messages[-1]["content"]


def _writes_query(messages: list[Message]) -> bool:
    return "Cypher" in messages[0]["content"]


@pytest.fixture
def script(fake_ollama: FakeOllama) -> Script:
    return Script(fake_ollama)
