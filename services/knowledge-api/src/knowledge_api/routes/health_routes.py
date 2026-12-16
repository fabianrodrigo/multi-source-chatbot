from collections.abc import Callable

from fastapi import APIRouter, Response, status
from neo4j.exceptions import DriverError, Neo4jError

from knowledge_api.errors import DependencyError
from knowledge_api.routes.dependencies import GraphStoreDep, VectorStoreDep

router = APIRouter(prefix="/health", tags=["health"])


def describe(check: Callable[[], None]) -> str:
    try:
        check()
    except DependencyError as error:
        return str(error)
    except (DriverError, Neo4jError) as error:
        return f"Neo4j is unavailable ({type(error).__name__})"
    return "ok"


@router.get("", responses={503: {"description": "At least one dependency is unavailable"}})
def get_health(graph: GraphStoreDep, vectors: VectorStoreDep, response: Response) -> dict[str, str]:
    """Check Neo4j, Chroma and Ollama."""
    result = {
        "neo4j": describe(graph.check),
        "chroma": describe(vectors.check_chroma),
        "ollama": describe(vectors.check_embeddings),
    }
    if any(value != "ok" for value in result.values()):
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return result
