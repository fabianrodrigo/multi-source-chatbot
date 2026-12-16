from playwright.sync_api import APIRequestContext


class Company:
    def __init__(self, api: APIRequestContext) -> None:
        self._api = api

    def graph(self) -> dict:
        return self._api.get("/graph?limit=1000").json()

    def names(self, node_type: str) -> set[str]:
        return {node["name"] for node in self.graph()["nodes"] if node["type"] == node_type}

    def status(self, project: str) -> str:
        return self._properties("Project", project)["status"]

    def incidents(self) -> dict[str, dict]:
        """Properties of each incident, with the projects it affects."""
        graph = self.graph()
        return {
            node["name"]: node["properties"]
            | {
                "affects": [
                    item["to"]["name"]
                    for item in graph["relationships"]
                    if item["type"] == "AFFECTS" and item["from"]["name"] == node["name"]
                ]
            }
            for node in graph["nodes"]
            if node["type"] == "Incident"
        }

    def projects_of(self, contractor: str) -> set[str]:
        return {
            item["to"]["name"]
            for item in self.graph()["relationships"]
            if item["type"] == "ASSIGNED_TO" and item["from"]["name"] == contractor
        }

    def change(self, node_type: str, name: str, **properties: object) -> None:
        response = self._api.put(
            f"/graph/nodes/{node_type}/{name}", data={"properties": properties}
        )
        assert response.ok, response.text()

    def assign(self, contractor: str, *projects: str) -> None:
        for project in projects:
            response = self._api.put(
                "/graph/relationships",
                data=_relationship("ASSIGNED_TO", ("Contractor", contractor), ("Project", project)),
            )
            assert response.ok, response.text()

    def add_skill(self, contractor: str, skill: str) -> None:
        response = self._api.put(
            "/graph/relationships",
            data=_relationship("HAS_SKILL", ("Contractor", contractor), ("Skill", skill)),
        )
        assert response.ok, response.text()

    def remove_skill(self, contractor: str, skill: str) -> None:
        response = self._api.delete(
            "/graph/relationships",
            data=_relationship("HAS_SKILL", ("Contractor", contractor), ("Skill", skill)),
        )
        assert response.ok, response.text()

    def _properties(self, node_type: str, name: str) -> dict:
        [found] = [
            node["properties"]
            for node in self.graph()["nodes"]
            if (node["type"], node["name"]) == (node_type, name)
        ]
        return found


def _relationship(kind: str, start: tuple[str, str], end: tuple[str, str]) -> dict:
    return {
        "type": kind,
        "from": {"type": start[0], "name": start[1]},
        "to": {"type": end[0], "name": end[1]},
    }
