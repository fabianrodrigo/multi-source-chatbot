import pytest

from factories import MARIA_KNOWS_ELECTRICAL, node, source, tower_contract

URL = "/graph/nodes/Contractor/Maria Lopez"


def test_put_creates_a_node(api):
    response = api.put(URL, data={"properties": {"available": True, "hourly_rate": 60}})

    assert response.status == 201
    assert response.json() == {
        "type": "Contractor",
        "name": "Maria Lopez",
        "properties": {"available": True, "hourly_rate": 60.0},
        "origins": ["action"],
    }


def test_put_updates_only_the_properties_sent(api):
    api.put(URL, data={"properties": {"available": True, "hourly_rate": 60}})

    response = api.put(
        "/graph/nodes/Contractor/maria  LOPEZ", data={"properties": {"available": False}}
    )

    assert response.status == 200
    assert response.json()["name"] == "Maria Lopez"
    assert response.json()["properties"] == {"available": False, "hourly_rate": 60.0}


def test_put_removes_a_property_with_null(api):
    api.put(URL, data={"properties": {"available": True, "hourly_rate": 60}})

    response = api.put(URL, data={"properties": {"hourly_rate": None}})

    assert response.json()["properties"] == {"available": True}


def test_names_can_contain_slashes(api):
    assert api.put("/graph/nodes/Skill/AC%2FDC repair", data={}).status == 201
    assert api.get("/graph").json()["nodes"][0]["name"] == "AC/DC repair"
    assert api.delete("/graph/nodes/Skill/AC%2FDC repair").status == 204


def test_a_node_changed_by_an_action_survives_its_source(api):
    api.put("/sources/tower", data=tower_contract())
    api.put("/graph/nodes/Project/Riverside Tower", data={"properties": {"status": "active"}})

    api.delete("/sources/tower")

    nodes = api.get("/graph").json()["nodes"]
    assert [(item["name"], item["origins"]) for item in nodes] == [("Riverside Tower", ["action"])]


def test_delete_removes_a_node_and_its_relationships(api):
    facts = {
        "nodes": [node("Contractor", "Maria Lopez"), node("Skill", "Electrical")],
        "relationships": [MARIA_KNOWS_ELECTRICAL],
    }
    api.put("/sources/a", data=source(**facts))

    assert api.delete(URL).status == 204

    graph = api.get("/graph").json()
    assert [item["name"] for item in graph["nodes"]] == ["Electrical"]
    assert graph["relationships"] == []


def test_delete_of_a_missing_node_returns_404(api):
    response = api.delete(URL)

    assert response.status == 404
    assert "Maria Lopez" in response.json()["detail"]


@pytest.mark.parametrize(
    ("url", "properties"),
    [
        ("/graph/nodes/Building/X", {}),
        (URL, {"status": "active"}),
        (URL, {"hourly_rate": -1}),
        ("/graph/nodes/Project/X", {"status": "unknown"}),
        ("/graph/nodes/Project/%20", {}),
    ],
    ids=["unknown type", "property of another type", "negative rate", "invalid status", "blank"],
)
def test_invalid_nodes_are_rejected(api, url, properties):
    response = api.put(url, data={"properties": properties})

    assert response.status == 422
    assert api.get("/graph").json()["nodes"] == []
