from typing import Annotated

from fastapi import Depends, Request

from knowledge_api.services.source_service import SourceService
from knowledge_api.stores.graph_store import GraphStore
from knowledge_api.stores.vector_store import VectorStore


def get_graph_store(request: Request) -> GraphStore:
    return request.app.state.graph_store


def get_vector_store(request: Request) -> VectorStore:
    return request.app.state.vector_store


def get_source_service(request: Request) -> SourceService:
    return request.app.state.source_service


GraphStoreDep = Annotated[GraphStore, Depends(get_graph_store)]
VectorStoreDep = Annotated[VectorStore, Depends(get_vector_store)]
SourceServiceDep = Annotated[SourceService, Depends(get_source_service)]
