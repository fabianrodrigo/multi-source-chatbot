import pytest

from factories import TOWER_NEEDS_ELECTRICAL, tower_contract


@pytest.fixture(autouse=True)
def tower(api):
    api.put("/sources/tower", data=tower_contract())


def test_get_returns_nodes_and_relationships(api):
    response = api.get("/graph")

    assert response.status == 200
    assert response.json() == {
        "nodes": [
            {
                "type": "Project",
                "name": "Riverside Tower",
                "properties": {"status": "planned", "location": "Boston"},
                "origins": ["tower"],
            },
            {"type": "Skill", "name": "Electrical", "properties": {}, "origins": ["tower"]},
        ],
        "relationships": [TOWER_NEEDS_ELECTRICAL | {"origins": ["tower"]}],
        "truncated": False,
    }


def test_get_filters_by_type(api):
    one = api.get("/graph?type=Skill").json()
    two = api.get("/graph?type=Skill&type=Project").json()

    assert [item["name"] for item in one["nodes"]] == ["Electrical"]
    assert one["relationships"] == []
    assert len(two["nodes"]) == 2
    assert len(two["relationships"]) == 1


def test_get_reports_when_the_limit_leaves_nodes_out(api):
    graph = api.get("/graph?limit=1").json()

    assert len(graph["nodes"]) == 1
    assert graph["truncated"] is True


@pytest.mark.parametrize("query", ["type=Building", "limit=0", "limit=1001"])
def test_invalid_queries_are_rejected(api, query):
    assert api.get(f"/graph?{query}").status == 422
