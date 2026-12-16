from typing import Annotated

from fastapi import APIRouter, Query

from knowledge_api.models.graph_models import Graph, NodeType
from knowledge_api.routes.dependencies import GraphStoreDep

router = APIRouter(prefix="/graph", tags=["graph"])


@router.get("")
def get_graph(
    store: GraphStoreDep,
    types: Annotated[list[NodeType] | None, Query(alias="type")] = None,
    limit: Annotated[int, Query(ge=1, le=1000)] = 200,
) -> Graph:
    """Get nodes and the relationships between them. Repeat `type` to include several types."""
    return store.get_graph(types or list(NodeType), limit)
