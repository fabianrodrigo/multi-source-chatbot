from fastapi import APIRouter, Response, status

from knowledge_api.errors import NotFoundError
from knowledge_api.models.graph_models import Relationship, StoredRelationship
from knowledge_api.routes.dependencies import GraphStoreDep

router = APIRouter(prefix="/graph/relationships", tags=["graph"])


def describe(relationship: Relationship) -> str:
    start, end = relationship.from_node, relationship.to_node
    return f"{start.type} '{start.name}' {relationship.type} {end.type} '{end.name}'"


@router.put("", responses={201: {"model": StoredRelationship}})
def save_relationship(
    relationship: Relationship, store: GraphStoreDep, response: Response
) -> StoredRelationship:
    """Create a relationship between existing nodes."""
    result = store.save_relationship(relationship)
    if result is None:
        raise NotFoundError(f"A node does not exist in: {describe(relationship)}")
    saved, created = result
    if created:
        response.status_code = status.HTTP_201_CREATED
    return saved


@router.delete("", status_code=status.HTTP_204_NO_CONTENT)
def delete_relationship(relationship: Relationship, store: GraphStoreDep) -> None:
    if not store.delete_relationship(relationship):
        raise NotFoundError(f"This relationship does not exist: {describe(relationship)}")
