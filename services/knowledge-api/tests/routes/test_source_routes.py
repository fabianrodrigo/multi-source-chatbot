import pytest

from factories import ELECTRICAL, TOWER, node, source, tower_contract


def graph_names(api) -> set[str]:
    return {item["name"] for item in api.get("/graph").json()["nodes"]}


def test_post_creates_a_source_in_both_databases(api, chunks):
    response = api.post("/sources", data=tower_contract())

    assert response.status == 201
    body = response.json()
    assert body["state"] == "ready"
    assert response.headers["location"] == f"/sources/{body['id']}"
    assert chunks(body["id"]) == [tower_contract()["text"]]
    assert graph_names(api) == {"Riverside Tower", "Electrical"}


def test_get_lists_sources_without_their_text(api):
    api.put("/sources/b", data=source(title="B"))
    api.put("/sources/a", data=source(title="A"))

    response = api.get("/sources")

    assert response.status == 200
    assert [item["id"] for item in response.json()] == ["a", "b"]
    assert "text" not in response.json()[0]


def test_get_returns_a_full_source(api):
    api.put("/sources/tower", data=tower_contract())

    response = api.get("/sources/tower")

    assert response.status == 200
    body = response.json()
    expected = tower_contract()
    assert {key: body[key] for key in expected} == expected


def test_put_creates_then_replaces_a_source(api, chunks):
    assert api.put("/sources/tower", data=tower_contract()).status == 201

    update = tower_contract(text="New text.", nodes=[node(*ELECTRICAL)], relationships=[])
    response = api.put("/sources/tower", data=update)

    assert response.status == 200
    assert response.json()["text"] == "New text."
    assert chunks("tower") == ["New text."]
    assert graph_names(api) == {"Electrical"}
    assert len(api.get("/sources").json()) == 1


def test_put_twice_does_not_duplicate_anything(api, chunks):
    api.put("/sources/tower", data=tower_contract())
    before = api.get("/graph").json()

    assert api.put("/sources/tower", data=tower_contract()).status == 200

    assert api.get("/graph").json() == before
    assert len(chunks("tower")) == 1


def test_long_text_is_split(api, chunks):
    text = "\n\n".join(f"Paragraph {number}. " + "word " * 80 for number in range(10))

    api.put("/sources/long", data=source(text=text))

    stored = chunks("long")
    assert len(stored) > 1
    assert all(len(chunk) <= 1000 for chunk in stored)


def test_delete_removes_a_source_from_both_databases(api, chunks):
    api.put("/sources/tower", data=tower_contract())
    api.put("/sources/other", data=source(text="Other text."))

    assert api.delete("/sources/tower").status == 204

    assert api.get("/sources/tower").status == 404
    assert chunks("tower") == []
    assert chunks("other") == ["Other text."]
    assert graph_names(api) == set()


def test_delete_keeps_facts_supported_by_another_source(api):
    api.put("/sources/tower", data=tower_contract())
    api.put("/sources/skills", data=source(nodes=[node(*ELECTRICAL)]))

    api.delete("/sources/tower")

    graph = api.get("/graph").json()
    assert [(item["name"], item["origins"]) for item in graph["nodes"]] == [
        ("Electrical", ["skills"])
    ]
    assert graph["relationships"] == []


def test_a_source_does_not_revert_the_status_set_by_an_action(api):
    api.put("/sources/tower", data=tower_contract())
    api.put("/graph/nodes/Project/Riverside Tower", data={"properties": {"status": "active"}})

    moved = [node(*TOWER, status="planned", location="Chicago"), node(*ELECTRICAL)]
    api.put("/sources/tower", data=tower_contract(nodes=moved))

    nodes = api.get("/graph?type=Project").json()["nodes"]
    assert nodes[0]["properties"] == {"status": "active", "location": "Chicago"}


@pytest.mark.parametrize("method", ["get", "delete"])
def test_a_missing_source_returns_404(api, method):
    response = getattr(api, method)("/sources/missing")

    assert response.status == 404
    assert "missing" in response.json()["detail"]


@pytest.mark.parametrize(
    "body",
    [
        {"title": "No text"},
        source(text="   "),
        source(unknown=[]),
        source(nodes=[{"type": "Building", "name": "X"}]),
        source(nodes=[node(*TOWER, status="unknown")]),
        source(nodes=[node(*TOWER, color="red")]),
        source(nodes=[node("Skill", "Electrical"), node("Skill", "ELECTRICAL")]),
        tower_contract(nodes=[node(*TOWER)]),
    ],
    ids=[
        "missing text",
        "blank text",
        "unknown field",
        "unknown type",
        "invalid value",
        "unknown property",
        "duplicated node",
        "relationship with unlisted node",
    ],
)
def test_invalid_sources_are_rejected(api, body):
    assert api.post("/sources", data=body).status == 422
    assert api.get("/sources").json() == []


def test_put_rejects_an_invalid_id(api):
    assert api.put("/sources/Not_Valid", data=source()).status == 422


@pytest.mark.fake_ollama
def test_a_dropped_connection_to_ollama_is_retried(api, fake_ollama):
    fake_ollama.failures = 1

    assert api.put("/sources/a", data=source()).status == 201


@pytest.mark.fake_ollama
def test_nothing_is_saved_when_ollama_fails(api, fake_ollama):
    fake_ollama.failures = 3

    response = api.put("/sources/a", data=tower_contract())

    assert response.status == 503
    assert "Ollama" in response.json()["detail"]
    assert api.get("/sources").json() == []
    assert graph_names(api) == set()


@pytest.mark.real_ollama
def test_embeddings_find_text_by_meaning(api, chroma, settings):
    from langchain_ollama import OllamaEmbeddings

    api.put("/sources/safety", data=source(text="Use a harness above two meters."))
    api.put("/sources/payment", data=source(text="Invoices are paid within thirty days."))

    model = OllamaEmbeddings(base_url=settings.embeddings_base_url, model=settings.embeddings_model)
    result = chroma.get_collection("documents", embedding_function=None).query(
        query_embeddings=[model.embed_query("working at heights")], n_results=1
    )

    assert result["metadatas"][0][0]["source_id"] == "safety"
