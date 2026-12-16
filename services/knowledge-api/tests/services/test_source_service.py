"""Failures between both databases, which cannot be caused through HTTP."""

import pytest

from factories import tower_contract
from knowledge_api.errors import DependencyError
from knowledge_api.models.source_models import SourceInput
from knowledge_api.services.source_service import SourceService
from knowledge_api.stores.graph_store import GraphStore
from knowledge_api.stores.vector_store import Chunk


class UnreliableVectorStore:
    def __init__(self) -> None:
        self.failing = False
        self.stored: dict[str, list[Chunk]] = {}

    def prepare(self, text: str) -> list[Chunk]:
        return [Chunk(text, [1.0])]

    def replace(self, source_id: str, version: str, title: str, chunks: list[Chunk]) -> None:
        self._check()
        self.stored[source_id] = chunks

    def delete(self, source_id: str) -> None:
        self._check()
        self.stored.pop(source_id, None)

    def _check(self) -> None:
        if self.failing:
            raise DependencyError("Chroma is unavailable")


@pytest.fixture
def vectors():
    return UnreliableVectorStore()


@pytest.fixture
def service(driver, empty_databases, vectors):
    return SourceService(GraphStore(driver), vectors)


SOURCE = SourceInput.model_validate(tower_contract())


def test_repeating_an_interrupted_save_finishes_it(service, vectors):
    vectors.failing = True
    with pytest.raises(DependencyError, match="repeat PUT /sources/tower"):
        service.save("tower", SOURCE)
    assert service.get("tower").state == "pending"

    vectors.failing = False
    source, _ = service.save("tower", SOURCE)

    assert source.state == "ready"
    assert "tower" in vectors.stored


def test_repeating_an_interrupted_delete_finishes_it(service, vectors):
    service.save("tower", SOURCE)
    vectors.failing = True
    with pytest.raises(DependencyError):
        service.delete("tower")
    assert service.get("tower").state == "deleting"

    vectors.failing = False
    service.delete("tower")

    assert service.list() == []
    assert vectors.stored == {}
