"""Databases that are unavailable or empty, checked without the HTTP server."""

import pytest

from agent.config import Settings
from agent.errors import ConfigurationError, DependencyError
from agent.informational.stores.document_reader import DocumentReader
from agent.informational.stores.graph_reader import GraphReader

CLOSED_PORT = 9


def settings(env: dict[str, str], **changes: object) -> Settings:
    values = {name.lower(): value for name, value in env.items()}
    return Settings(_env_file=None, **(values | changes))


def test_neo4j_unavailable(agent_env):
    reader = GraphReader(settings(agent_env, neo4j_uri=f"bolt://127.0.0.1:{CLOSED_PORT}"))

    with pytest.raises(DependencyError, match="Neo4j is unavailable"):
        reader.skill_names()


def test_neo4j_rejects_the_password(agent_env):
    reader = GraphReader(settings(agent_env, neo4j_password="wrong-password"))

    with pytest.raises(ConfigurationError, match="Neo4j rejected"):
        reader.skill_names()


def test_chroma_unavailable(agent_env):
    reader = DocumentReader(settings(agent_env, chroma_port=CLOSED_PORT))

    with pytest.raises(DependencyError, match="Chroma is unavailable"):
        reader.search("anything", 5)


@pytest.mark.fake_ollama
def test_vectors_from_another_model_are_rejected(agent_env, sample_data):
    reader = DocumentReader(settings(agent_env, embeddings_model="another-model"))

    with pytest.raises(ConfigurationError, match="another-model"):
        reader.search("anything", 5)
