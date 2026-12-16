from fastapi import APIRouter, Response, status

from knowledge_api.models.source_models import Source, SourceId, SourceInput, SourceSummary
from knowledge_api.routes.dependencies import SourceServiceDep

router = APIRouter(prefix="/sources", tags=["sources"])


@router.post("", status_code=status.HTTP_201_CREATED)
def create_source(source: SourceInput, service: SourceServiceDep, response: Response) -> Source:
    """Create a source with a generated ID."""
    created = service.create(source)
    response.headers["Location"] = f"/sources/{created.id}"
    return created


@router.get("")
def list_sources(service: SourceServiceDep) -> list[SourceSummary]:
    """List sources, without their text."""
    return service.list()


@router.get("/{source_id}")
def get_source(source_id: SourceId, service: SourceServiceDep) -> Source:
    return service.get(source_id)


@router.put("/{source_id}", responses={201: {"model": Source}})
def save_source(
    source_id: SourceId, source: SourceInput, service: SourceServiceDep, response: Response
) -> Source:
    """Create or replace a source with a known ID."""
    saved, created = service.save(source_id, source)
    if created:
        response.status_code = status.HTTP_201_CREATED
    return saved


@router.delete("/{source_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_source(source_id: SourceId, service: SourceServiceDep) -> None:
    """Delete a source, its text and the facts that nothing else supports."""
    service.delete(source_id)
