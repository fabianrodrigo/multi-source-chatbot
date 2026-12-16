import pytest

from factories import MARIA, MARIA_ON_TOWER, TOWER, node, relationship, source

URL = "/graph/relationships"


@pytest.fixture
def nodes(api):
    api.put("/sources/a", data=source(nodes=[node(*MARIA), node(*TOWER)]))


def test_put_creates_a_relationship_once(api, nodes):
    response = api.put(URL, data=MARIA_ON_TOWER)

    assert response.status == 201
    assert response.json() == MARIA_ON_TOWER | {"origins": ["action"]}
    assert api.put(URL, data=MARIA_ON_TOWER).status == 200
    assert len(api.get("/graph").json()["relationships"]) == 1


def test_an_assignment_survives_its_source(api, nodes):
    api.put(URL, data=MARIA_ON_TOWER)

    api.delete("/sources/a")

    graph = api.get("/graph").json()
    assert {item["name"] for item in graph["nodes"]} == {"Maria Lopez", "Riverside Tower"}
    assert graph["relationships"] == [MARIA_ON_TOWER | {"origins": ["action"]}]


def test_put_requires_existing_nodes(api):
    response = api.put(URL, data=MARIA_ON_TOWER)

    assert response.status == 404
    assert "Maria Lopez" in response.json()["detail"]
    assert api.get("/graph").json()["nodes"] == []


def test_delete_removes_only_the_relationship(api, nodes):
    api.put(URL, data=MARIA_ON_TOWER)

    assert api.delete(URL, data=MARIA_ON_TOWER).status == 204

    graph = api.get("/graph").json()
    assert len(graph["nodes"]) == 2
    assert graph["relationships"] == []


def test_delete_of_a_missing_relationship_returns_404(api, nodes):
    assert api.delete(URL, data=MARIA_ON_TOWER).status == 404


@pytest.mark.parametrize(
    "body",
    [relationship("ASSIGNED_TO", TOWER, MARIA), relationship("LIKES", MARIA, TOWER)],
    ids=["wrong direction", "unknown type"],
)
def test_invalid_relationships_are_rejected(api, nodes, body):
    assert api.put(URL, data=body).status == 422
