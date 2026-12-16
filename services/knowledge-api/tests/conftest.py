from collections.abc import Callable, Iterator

import chromadb
import pytest
from langchain_ollama import OllamaEmbeddings
from playwright.sync_api import APIRequestContext, Playwright


@pytest.fixture
def api(
    knowledge_api_url: str, playwright: Playwright, empty_databases: None
) -> Iterator[APIRequestContext]:
    context = playwright.request.new_context(base_url=knowledge_api_url, timeout=180_000)
    yield context
    context.dispose()


@pytest.fixture
def chunks(chroma: chromadb.ClientAPI) -> Callable[[str], list[str]]:
    """Return the texts stored in Chroma for a source."""

    def get(source_id: str) -> list[str]:
        collection = chroma.get_collection("documents", embedding_function=None)
        return collection.get(where={"source_id": source_id})["documents"]

    return get


@pytest.fixture
def search(
    chroma: chromadb.ClientAPI, service_env: dict[str, str]
) -> Callable[[str, int], list[str]]:
    """Return the IDs of the sources closest to a text."""

    def find(text: str, results: int) -> list[str]:
        model = OllamaEmbeddings(
            base_url=service_env["EMBEDDINGS_BASE_URL"], model=service_env["EMBEDDINGS_MODEL"]
        )
        found = chroma.get_collection("documents", embedding_function=None).query(
            query_embeddings=[model.embed_query(text)], n_results=results
        )
        return [item["source_id"] for item in found["metadatas"][0]]

    return find
