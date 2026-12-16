"""Calls the informational subgraph over HTTP, with an imitated model."""

import pytest

pytestmark = [pytest.mark.fake_ollama, pytest.mark.usefixtures("sample_data")]

WELDERS = "MATCH (c:Contractor)-[:HAS_SKILL]->(:Skill {name: 'Welding'}) RETURN c.name AS name"


def test_the_graph_is_available(api):
    response = api.post("/assistants/search", data={})

    assert [item["graph_id"] for item in response.json()] == ["informational"]


def test_both_searches_reach_the_answer(ask, script):
    script.queries = [WELDERS]
    script.answer = "John Smith and Emma Wilson."

    result = ask("Who has the Welding skill?")

    assert result == {"answer": "John Smith and Emma Wilson.", "sources": []}
    assert '<source number="1" title="' in script.answer_prompt
    assert "John Smith" in script.answer_prompt
    assert "Emma Wilson" in script.answer_prompt
    assert script.answer_prompt.endswith("Question: Who has the Welding skill?")


def test_only_cited_and_existing_sources_are_listed(ask, script):
    script.answer = "Text [1]. Both [1, 2]. Invented [99]."

    sources = ask("invoices paid within 30 days")["sources"]

    assert [source["number"] for source in sources] == [1, 2]
    assert all(source["type"] == "document" for source in sources)
    assert f'<source number="1" title="{sources[0]["title"]}">' in script.answer_prompt
    assert sources[0]["source_id"] == sources[0]["title"].lower().replace(" ", "-")


def test_the_graph_is_the_last_source(ask, script):
    script.queries = [WELDERS]
    script.answer = " ".join(f"[{number}]" for number in range(1, 10))

    sources = ask("Who has the Welding skill?")["sources"]

    assert sources[-1] == {"number": len(sources), "type": "graph", "title": "Knowledge graph"}
    assert [source["type"] for source in sources[:-1]] == ["document"] * (len(sources) - 1)


def test_the_model_knows_the_skills_and_the_date(ask, script):
    ask("Who can weld?")

    prompt = script.query_requests[0][0]["content"]
    assert "Carpentry, Electrical, HVAC" in prompt
    assert "Today is '2026-12-16'" in prompt


def test_an_incomplete_query_is_requested_again(ask, script):
    script.queries = [script.INCOMPLETE, WELDERS]

    ask("Who has the Welding skill?")

    assert "too long" in script.query_requests[1][-1]["content"]
    assert "John Smith" in script.answer_prompt


def test_the_length_of_every_reply_is_limited(ask, script):
    ask("Who has the Welding skill?")

    assert [options["num_predict"] for options in script.ollama.chat_options] == [2000, 2000]


@pytest.mark.parametrize(
    "query",
    [
        "MATCH (n) DETACH DELETE n",
        "CREATE (:Contractor {name: 'Intruder'}) RETURN 1 AS done",
        "MATCH (p:Project) SET p.status = 'completed' RETURN p.name AS name",
    ],
    ids=["delete", "create", "update"],
)
def test_the_model_cannot_change_the_data(ask, script, driver, query):
    def snapshot():
        return driver.execute_query(
            "MATCH (n) RETURN properties(n) AS data ORDER BY elementId(n)"
        ).records

    before = snapshot()
    script.queries = [query]

    result = ask("Change everything")

    assert result["answer"] == script.answer
    assert "could not be checked" in script.answer_prompt
    assert snapshot() == before


def test_a_rejected_query_is_corrected(ask, script):
    script.queries = ["MATCH (c:Contractor RETURN c", WELDERS]

    ask("Who has the Welding skill?")

    assert len(script.query_requests) == 2
    assert "The query failed" in script.query_requests[1][-1]["content"]
    assert "John Smith" in script.answer_prompt


def test_documents_are_used_when_the_query_fails_twice(ask, script):
    script.queries = ["not a query"]

    result = ask("invoices paid within 30 days")

    assert len(script.query_requests) == 2
    assert "The knowledge graph could not be checked." in script.answer_prompt
    assert result["sources"][0]["type"] == "document"


def test_long_results_are_limited(ask, script):
    script.queries = ["UNWIND range(1, 1000) AS number RETURN number"]

    ask("List everything")

    assert '{"number": 50}' in script.answer_prompt
    assert '{"number": 51}' not in script.answer_prompt
    assert "more rows that are not shown" in script.answer_prompt


def test_a_dropped_connection_is_retried(ask, script):
    script.ollama.failures = 1

    assert ask("Who has the Welding skill?")["answer"] == script.answer


def test_an_unavailable_model_returns_a_clear_error(ask, script):
    script.ollama.failures = 100

    error = ask("Who has the Welding skill?")["__error__"]

    assert error["error"] == "DependencyError"
    assert "Ollama is unavailable" in error["message"]


def test_an_incomplete_answer_returns_a_clear_error(ask, script):
    script.answer = script.INCOMPLETE

    error = ask("Who has the Welding skill?")["__error__"]

    assert error == {"error": "IncompleteReplyError", "message": "The model's reply was too long"}


def test_a_missing_question_is_an_error(api):
    response = api.post("/runs/wait", data={"assistant_id": "informational", "input": {}})

    assert response.status >= 400 or "__error__" in response.json()
