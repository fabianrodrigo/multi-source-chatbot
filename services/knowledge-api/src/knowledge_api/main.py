"""Run with: uv run --package knowledge-api uvicorn knowledge_api.main:create_app --factory"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from neo4j import GraphDatabase, NotificationMinimumSeverity
from neo4j.exceptions import DriverError, Neo4jError

from knowledge_api.config import Settings
from knowledge_api.errors import DependencyError, NotFoundError
from knowledge_api.routes import (
    graph_routes,
    health_routes,
    node_routes,
    relationship_routes,
    source_routes,
)
from knowledge_api.services.source_service import SourceService
from knowledge_api.stores.graph_store import GraphStore
from knowledge_api.stores.vector_store import VectorStore

NEO4J_TIMEOUT = 5


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        with GraphDatabase.driver(
            settings.neo4j_uri,
            auth=(settings.neo4j_user, settings.neo4j_password),
            connection_timeout=NEO4J_TIMEOUT,
            connection_acquisition_timeout=NEO4J_TIMEOUT,
            max_transaction_retry_time=NEO4J_TIMEOUT,
            # An empty graph causes a warning for each type that does not exist yet.
            notifications_min_severity=NotificationMinimumSeverity.OFF,
        ) as driver:
            graph = GraphStore(driver)
            graph.create_constraints()
            vectors = VectorStore(
                settings.chroma_host,
                settings.chroma_port,
                settings.embeddings_base_url,
                settings.embeddings_model,
            )
            app.state.graph_store = graph
            app.state.vector_store = vectors
            app.state.source_service = SourceService(graph, vectors)
            yield

    app = FastAPI(title="Knowledge API", lifespan=lifespan)
    for module in (
        source_routes,
        node_routes,
        relationship_routes,
        graph_routes,
        health_routes,
    ):
        app.include_router(module.router)

    @app.exception_handler(NotFoundError)
    def not_found(_: Request, error: NotFoundError) -> JSONResponse:
        return JSONResponse({"detail": str(error)}, status_code=404)

    @app.exception_handler(DependencyError)
    def dependency_failed(_: Request, error: DependencyError) -> JSONResponse:
        return JSONResponse({"detail": str(error)}, status_code=503)

    @app.exception_handler(DriverError)
    @app.exception_handler(Neo4jError)
    def neo4j_failed(_: Request, error: Exception) -> JSONResponse:
        return JSONResponse(
            {"detail": f"Neo4j is unavailable ({type(error).__name__})"}, status_code=503
        )

    return app
