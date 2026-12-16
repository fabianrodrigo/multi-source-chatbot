import os
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]


def seed(api_url: str) -> str:
    return subprocess.run(
        [sys.executable, ROOT / "scripts" / "seed.py"],
        env=os.environ | {"KNOWLEDGE_API_URL": api_url},
        capture_output=True,
        text=True,
        check=True,
    ).stdout


def test_seeding_twice_does_not_create_duplicates(api, api_url, chroma):
    assert seed(api_url).count("created") == 8
    graph = api.get("/graph").json()
    chunks = chroma.get_collection("documents", embedding_function=None).count()

    assert seed(api_url).count("updated") == 8

    assert api.get("/graph").json() == graph
    assert chroma.get_collection("documents", embedding_function=None).count() == chunks
    types = [node["type"] for node in graph["nodes"]]
    assert {type: types.count(type) for type in set(types)} == {
        "Contractor": 10,
        "Skill": 8,
        "Project": 6,
        "Client": 4,
    }


@pytest.mark.real_ollama
def test_the_sample_documents_can_be_found_by_meaning(api, api_url, chroma, settings):
    from langchain_ollama import OllamaEmbeddings

    seed(api_url)
    model = OllamaEmbeddings(base_url=settings.embeddings_base_url, model=settings.embeddings_model)

    result = chroma.get_collection("documents", embedding_function=None).query(
        query_embeddings=[model.embed_query("working at heights")], n_results=3
    )

    assert "safety-manual" in [item["source_id"] for item in result["metadatas"][0]]
