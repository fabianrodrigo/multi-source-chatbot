"""Runs the real API against temporary databases, so development data is never touched.

By default Ollama is imitated. Use `--ollama real` to use the server configured in .env.
"""

import socket
import time
from collections.abc import Iterator
from threading import Thread

import chromadb
import pytest
import uvicorn
from neo4j import Driver, GraphDatabase
from playwright.sync_api import APIRequestContext, Playwright
from testcontainers.core.container import DockerContainer
from testcontainers.core.wait_strategies import HttpWaitStrategy

from fake_ollama import FakeOllama
from knowledge_api.config import Settings
from knowledge_api.main import create_app

# Keep these versions equal to those in docker-compose.yml.
CHROMA_IMAGE = "chromadb/chroma:1.5.9"
NEO4J_IMAGE = "neo4j:5.26.35-community"
NEO4J_PASSWORD = "test-password"
FAKE_MODEL = "fake-embeddings"


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption("--ollama", choices=["fake", "real"], default="fake")


def pytest_configure(config: pytest.Config) -> None:
    config.addinivalue_line("markers", "fake_ollama: needs the imitated Ollama")
    config.addinivalue_line("markers", "real_ollama: needs the real Ollama")


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    mode = config.getoption("--ollama")
    other = "fake" if mode == "real" else "real"
    skip = pytest.mark.skip(reason=f"needs --ollama {other}")
    for item in items:
        if item.get_closest_marker(f"{other}_ollama"):
            item.add_marker(skip)


@pytest.fixture(scope="session")
def fake_ollama() -> Iterator[FakeOllama]:
    server = FakeOllama(FAKE_MODEL)
    yield server
    server.stop()


@pytest.fixture(scope="session")
def settings(pytestconfig: pytest.Config, request: pytest.FixtureRequest) -> Iterator[Settings]:
    if pytestconfig.getoption("--ollama") == "real":
        configured = Settings()
        embeddings = (configured.embeddings_base_url, configured.embeddings_model)
    else:
        embeddings = (request.getfixturevalue("fake_ollama").url, FAKE_MODEL)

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
        yield Settings(
            _env_file=None,
            embeddings_base_url=embeddings[0],
            embeddings_model=embeddings[1],
            chroma_host=chroma.get_container_host_ip(),
            chroma_port=int(chroma.get_exposed_port(8000)),
            neo4j_uri=f"bolt://{neo4j.get_container_host_ip()}:{neo4j.get_exposed_port(7687)}",
            neo4j_user="neo4j",
            neo4j_password=NEO4J_PASSWORD,
        )


@pytest.fixture(scope="session")
def driver(settings: Settings) -> Iterator[Driver]:
    auth = (settings.neo4j_user, settings.neo4j_password)
    with GraphDatabase.driver(settings.neo4j_uri, auth=auth) as driver:
        driver.verify_connectivity()
        yield driver


@pytest.fixture(scope="session")
def chroma(settings: Settings) -> chromadb.ClientAPI:
    return chromadb.HttpClient(host=settings.chroma_host, port=settings.chroma_port)


@pytest.fixture(scope="session")
def api_url(settings: Settings, driver: Driver) -> Iterator[str]:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    server = uvicorn.Server(
        uvicorn.Config(create_app(settings), host="127.0.0.1", port=port, log_level="warning")
    )
    thread = Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.monotonic() + 30
    while not server.started:
        if not thread.is_alive() or time.monotonic() > deadline:
            raise RuntimeError("the Knowledge API did not start")
        time.sleep(0.1)
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    thread.join(timeout=10)


@pytest.fixture
def api(api_url: str, playwright: Playwright, empty_databases: None) -> Iterator[APIRequestContext]:
    context = playwright.request.new_context(base_url=api_url, timeout=180_000)
    yield context
    context.dispose()


@pytest.fixture
def empty_databases(driver: Driver, chroma: chromadb.ClientAPI) -> None:
    driver.execute_query("MATCH (n) DETACH DELETE n")
    for collection in chroma.list_collections():
        stored = chroma.get_collection(collection.name, embedding_function=None)
        if ids := stored.get(include=[])["ids"]:
            stored.delete(ids=ids)


@pytest.fixture
def chunks(chroma: chromadb.ClientAPI):
    """Return the texts stored in Chroma for a source."""

    def get(source_id: str) -> list[str]:
        collection = chroma.get_collection("documents", embedding_function=None)
        return collection.get(where={"source_id": source_id})["documents"]

    return get
