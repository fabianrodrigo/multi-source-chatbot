"""Pytest plugin with temporary databases, so tests never touch development data.

By default Ollama is imitated. Use `--ollama real` to use the server configured in .env.
"""

import sys
from collections.abc import Iterator
from pathlib import Path

import chromadb
import pytest
from dotenv import dotenv_values
from neo4j import Driver, GraphDatabase
from testcontainers.core.container import DockerContainer
from testcontainers.core.wait_strategies import HttpWaitStrategy

from test_support.fake_ollama import FakeOllama
from test_support.servers import free_port, run_server

ROOT = Path(__file__).resolve().parents[3]

# Keep these versions equal to those in docker-compose.yml.
CHROMA_IMAGE = "chromadb/chroma:1.5.9"
NEO4J_IMAGE = "neo4j:5.26.35-community"
NEO4J_PASSWORD = "test-password"
FAKE_MODEL = "fake-model"
OLLAMA_VARIABLES = ("LLM_BASE_URL", "LLM_MODEL", "EMBEDDINGS_BASE_URL", "EMBEDDINGS_MODEL")


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption("--ollama", choices=["fake", "real"], default="fake")


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line("markers", "fake_ollama: needs the imitated Ollama")
    config.addinivalue_line("markers", "real_ollama: needs the real Ollama")


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    other = "fake" if config.getoption("--ollama") == "real" else "real"
    skip = pytest.mark.skip(reason=f"needs --ollama {other}")
    for item in items:
        if item.get_closest_marker(f"{other}_ollama"):
            item.add_marker(skip)


@pytest.fixture(scope="session")
def fake_ollama_server() -> Iterator[FakeOllama]:
    server = FakeOllama(FAKE_MODEL)
    yield server
    server.stop()


@pytest.fixture
def fake_ollama(fake_ollama_server: FakeOllama) -> Iterator[FakeOllama]:
    fake_ollama_server.reset()
    yield fake_ollama_server
    fake_ollama_server.reset()


@pytest.fixture(scope="session")
def service_env(
    pytestconfig: pytest.Config, request: pytest.FixtureRequest
) -> Iterator[dict[str, str]]:
    """Environment variables that connect a service to the temporary databases."""
    if pytestconfig.getoption("--ollama") == "real":
        configured = dotenv_values(ROOT / ".env")
        ollama = {name: configured[name] for name in OLLAMA_VARIABLES}
    else:
        url = request.getfixturevalue("fake_ollama_server").url
        ollama = dict(zip(OLLAMA_VARIABLES, (url, FAKE_MODEL, url, FAKE_MODEL), strict=True))

    chroma = (
        DockerContainer(CHROMA_IMAGE)
        .with_exposed_ports(8000)
        .waiting_for(HttpWaitStrategy(8000, "/api/v2/heartbeat"))
    )
    neo4j = (
        DockerContainer(NEO4J_IMAGE)
        .with_exposed_ports(7474, 7687)
        .with_env("NEO4J_AUTH", f"neo4j/{NEO4J_PASSWORD}")
        .waiting_for(HttpWaitStrategy(7474))
    )
    with chroma, neo4j:
        yield ollama | {
            "CHROMA_HOST": chroma.get_container_host_ip(),
            "CHROMA_PORT": str(chroma.get_exposed_port(8000)),
            "NEO4J_URI": (f"bolt://{neo4j.get_container_host_ip()}:{neo4j.get_exposed_port(7687)}"),
            "NEO4J_USER": "neo4j",
            "NEO4J_PASSWORD": NEO4J_PASSWORD,
        }


@pytest.fixture(scope="session")
def driver(service_env: dict[str, str]) -> Iterator[Driver]:
    auth = (service_env["NEO4J_USER"], service_env["NEO4J_PASSWORD"])
    with GraphDatabase.driver(service_env["NEO4J_URI"], auth=auth) as driver:
        driver.verify_connectivity()
        yield driver


@pytest.fixture(scope="session")
def chroma(service_env: dict[str, str]) -> chromadb.ClientAPI:
    return chromadb.HttpClient(
        host=service_env["CHROMA_HOST"], port=int(service_env["CHROMA_PORT"])
    )


@pytest.fixture
def empty_databases(driver: Driver, chroma: chromadb.ClientAPI) -> None:
    driver.execute_query("MATCH (n) DETACH DELETE n")
    for collection in chroma.list_collections():
        stored = chroma.get_collection(collection.name, embedding_function=None)
        if ids := stored.get(include=[])["ids"]:
            stored.delete(ids=ids)


@pytest.fixture(scope="session")
def knowledge_api_url(service_env: dict[str, str], driver: Driver) -> Iterator[str]:
    port = free_port()
    command = [sys.executable, "-m", "uvicorn", "knowledge_api.main:create_app", "--factory"]
    with run_server(
        [*command, "--port", str(port)], service_env, f"http://127.0.0.1:{port}", "/docs", ROOT
    ) as url:
        yield url
