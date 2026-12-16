"""Checks the answers of the real model to the questions in data/README.md.

Run with: pytest --ollama real tests/test_evaluation.py
"""

import pytest

REPETITIONS = 3

# (question, texts that must appear, texts that must not appear)
QUESTIONS = {
    "text": ("How long does the company take to pay invoices?", ["30 days"], []),
    "graph": (
        "Who has the Welding skill?",
        ["John Smith", "Emma Wilson"],
        ["Maria Lopez", "Ana Torres", "David Chen", "Peter Novak", "Aisha Khan"],
    ),
    "rule and skills": (
        "Who can lead the facade work on Riverside Tower?",
        ["John Smith", "Peter Novak", "Scaffolding"],
        [],
    ),
    "expired certification": (
        "Can David Chen be assigned to Riverside Tower?",
        ["No", "expired"],
        [],
    ),
    "best candidate": (
        "Who is the best electrician for Riverside Tower? Reply with one name.",
        ["Maria Lopez"],
        [],
    ),
    "certification expired after the start": (
        "Who can do the electrical work at Lakeside Clinic? Reply only with names.",
        ["Maria Lopez"],
        ["David Chen"],
    ),
    "tie": (
        "Which client has the most projects?",
        ["Northwind Properties", "City of Lakeview"],
        [],
    ),
    "missing information": ("What is the parental leave policy?", ["not available"], []),
}


# One has nothing to cite, and the other asks for names only.
WITHOUT_SOURCES = {"missing information", "certification expired after the start"}


@pytest.mark.real_ollama
@pytest.mark.parametrize("repetition", range(1, REPETITIONS + 1))
@pytest.mark.parametrize("case", QUESTIONS)
def test_answer(ask, sample_data, case, repetition):
    question, expected, unexpected = QUESTIONS[case]

    result = ask(question)

    print(f"\n{question}\n{result}")
    answer = result["answer"].lower()
    assert [text for text in expected if text.lower() not in answer] == []
    assert [text for text in unexpected if text.lower() in answer] == []
    if case not in WITHOUT_SOURCES:
        assert result["sources"]
