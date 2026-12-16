"""Keeps Neo4j and Chroma in sync when a source changes.

The databases do not share transactions. Neo4j keeps the state of each source, so an interrupted
operation stays visible and repeating it finishes the work.
"""

from threading import Lock
from uuid import uuid4

from knowledge_api.errors import DependencyError, NotFoundError
from knowledge_api.models.source_models import Source, SourceInput, SourceState, SourceSummary
from knowledge_api.stores.graph_store import GraphStore
from knowledge_api.stores.vector_store import VectorStore


class SourceService:
    def __init__(self, graph: GraphStore, vectors: VectorStore) -> None:
        self._graph = graph
        self._vectors = vectors
        # Two simultaneous changes could leave each database with a different version.
        self._write_lock = Lock()

    def list(self) -> list[SourceSummary]:
        return self._graph.list_sources()

    def get(self, source_id: str) -> Source:
        source = self._graph.get_source(source_id)
        if source is None:
            raise NotFoundError(f"Source '{source_id}' does not exist")
        return source

    def create(self, source: SourceInput) -> Source:
        saved, _ = self.save(str(uuid4()), source)
        return saved

    def save(self, source_id: str, source: SourceInput) -> tuple[Source, bool]:
        """Create or replace a source. Return it and whether it is new."""
        chunks = self._vectors.prepare(source.text)
        with self._write_lock:
            created = self._graph.save_source(source_id, source)
            try:
                self._vectors.replace(source_id, uuid4().hex, source.title, chunks)
            except DependencyError as error:
                raise DependencyError(
                    f"{error}. Source '{source_id}' is incomplete: repeat PUT /sources/{source_id}"
                ) from error
            self._graph.set_source_state(source_id, SourceState.READY)
            return self.get(source_id), created

    def delete(self, source_id: str) -> None:
        with self._write_lock:
            if not self._graph.set_source_state(source_id, SourceState.DELETING):
                raise NotFoundError(f"Source '{source_id}' does not exist")
            self._vectors.delete(source_id)
            self._graph.delete_source(source_id)
