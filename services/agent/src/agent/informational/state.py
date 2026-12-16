from typing import Any, Literal, NotRequired, TypedDict


class Passage(TypedDict):
    source_id: str
    title: str
    text: str


class Facts(TypedDict):
    query: str
    rows: list[dict[str, Any]]
    truncated: bool
    error: str | None


class CitedSource(TypedDict):
    number: int  # As cited in the answer, for example [1]
    type: Literal["document", "graph"]
    title: str
    source_id: NotRequired[str]  # Only for documents


class Question(TypedDict):
    question: str


class Answer(TypedDict):
    answer: str
    sources: list[CitedSource]


class State(Question, Answer):
    passages: list[Passage]
    facts: Facts
    checks: list[str]  # Notes of the model before answering
