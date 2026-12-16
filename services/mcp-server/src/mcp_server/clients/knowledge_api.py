from collections.abc import Container
from typing import Any
from urllib.parse import quote

import httpx

from mcp_server.errors import KnowledgeApiError
from mcp_server.models import Contractor, Facts, Project

TIMEOUT = 30
MAX_NODES = 1000


class KnowledgeApi:
    """Reads the facts needed to check an action, and writes its changes."""

    def __init__(self, url: str) -> None:
        self._client = httpx.Client(base_url=url, timeout=TIMEOUT)

    def get_facts(self) -> Facts:
        graph = self._request(
            "GET",
            "/graph",
            params={"type": ["Contractor", "Project", "Skill"], "limit": MAX_NODES},
        ).json()
        if graph["truncated"]:
            # With incomplete facts, a rule could seem to be met when it is not.
            raise KnowledgeApiError(
                "The action was not executed: there are too many nodes to check"
            )
        contractors, projects = {}, {}
        for node in graph["nodes"]:
            if node["type"] == "Contractor":
                contractors[node["name"]] = Contractor(name=node["name"], **node["properties"])
            elif node["type"] == "Project":
                projects[node["name"]] = Project(name=node["name"], **node["properties"])
        for relationship in graph["relationships"]:
            start, end = relationship["from"]["name"], relationship["to"]["name"]
            match relationship["type"]:
                case "HAS_SKILL":
                    contractors[start].skills.add(end)
                case "REQUIRES_SKILL":
                    projects[start].required_skills.add(end)
                case "ASSIGNED_TO":
                    contractors[start].projects.add(end)
        return Facts(contractors=contractors, projects=projects)

    def save_node(self, node_type: str, name: str, properties: dict[str, Any]) -> None:
        self._request("PUT", _node_path(node_type, name), json={"properties": properties})

    def delete_node(self, node_type: str, name: str) -> None:
        """Delete a node, if it exists."""
        self._request("DELETE", _node_path(node_type, name), accept={404})

    def save_relationship(
        self, relationship_type: str, start: tuple[str, str], end: tuple[str, str]
    ) -> None:
        self._request(
            "PUT",
            "/graph/relationships",
            json={
                "type": relationship_type,
                "from": {"type": start[0], "name": start[1]},
                "to": {"type": end[0], "name": end[1]},
            },
        )

    def _request(
        self, method: str, path: str, accept: Container[int] = (), **options: Any
    ) -> httpx.Response:
        try:
            response = self._client.request(method, path, **options)
        except httpx.TransportError as error:
            raise KnowledgeApiError(
                f"The action was not completed: the Knowledge API is unavailable "
                f"({type(error).__name__})"
            ) from error
        if response.is_error and response.status_code not in accept:
            raise KnowledgeApiError(
                f"The action was not completed: the Knowledge API returned an error "
                f"({response.status_code})"
            )
        return response


def _node_path(node_type: str, name: str) -> str:
    return f"/graph/nodes/{node_type}/{quote(name, safe='')}"
