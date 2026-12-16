import pytest


def test_get_reports_every_dependency(api):
    response = api.get("/health")

    assert response.status == 200
    assert response.json() == {"neo4j": "ok", "chroma": "ok", "ollama": "ok"}


@pytest.mark.fake_ollama
def test_get_returns_503_when_the_model_is_missing(api, fake_ollama, monkeypatch):
    monkeypatch.setattr(fake_ollama, "model", "another-model")

    response = api.get("/health")

    assert response.status == 503
    assert "fake-embeddings" in response.json()["ollama"]
    assert response.json()["neo4j"] == "ok"


def test_the_documentation_page_is_available(api):
    assert api.get("/docs").status == 200
