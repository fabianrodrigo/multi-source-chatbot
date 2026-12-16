from typing import Annotated

from fastapi import APIRouter, Path, Response, status
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError

from knowledge_api.errors import NotFoundError
from knowledge_api.models.graph_models import (
    Name,
    Node,
    NodeRef,
    NodeType,
    NodeUpdate,
    StoredNode,
)
from knowledge_api.routes.dependencies import GraphStoreDep

# The name uses the path converter because names can contain slashes.
router = APIRouter(prefix="/graph/nodes/{node_type}/{name:path}", tags=["graph"])

NodeName = Annotated[Name, Path()]


@router.put("", responses={201: {"model": StoredNode}})
def save_node(
    node_type: NodeType,
    name: NodeName,
    update: NodeUpdate,
    store: GraphStoreDep,
    response: Response,
) -> StoredNode:
    """Create a node, or update only the properties sent. A null value removes a property."""
    try:
        node = Node(type=node_type, name=name, properties=update.properties)
    except ValidationError as error:
        # The valid properties depend on the type in the path, so FastAPI cannot check them.
        details = [item | {"loc": ("body", "properties", *item["loc"])} for item in error.errors()]
        raise RequestValidationError(details) from error
    saved, created = store.save_node(node)
    if created:
        response.status_code = status.HTTP_201_CREATED
    return saved


@router.delete("", status_code=status.HTTP_204_NO_CONTENT)
def delete_node(node_type: NodeType, name: NodeName, store: GraphStoreDep) -> None:
    """Delete a node and its relationships."""
    if not store.delete_node(NodeRef(type=node_type, name=name)):
        raise NotFoundError(f"{node_type} '{name}' does not exist")
