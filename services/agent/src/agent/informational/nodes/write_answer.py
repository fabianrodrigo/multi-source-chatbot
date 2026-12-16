import json
import re
from collections.abc import Callable
from datetime import date

from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel

from agent.informational.prompts import WRITE_ANSWER
from agent.informational.state import CitedSource, Facts, State
from agent.llm import LanguageModel

# Also accepts several numbers together, such as [1, 2]
CITATION = re.compile(r"\[(\d+(?:\s*,\s*\d+)*)\]")


class CheckedAnswer(BaseModel):
    """The model writes the checks first, so its answer follows from them."""

    checks: list[str]
    answer: str


class WriteAnswer:
    def __init__(self, model: LanguageModel, today: Callable[[], date]) -> None:
        self._model = model
        self._today = today

    def __call__(self, state: State) -> dict:
        sources, contents = _number_sources(state)
        blocks = [
            f'<source number="{source["number"]}" title="{source["title"]}">\n{content}\n</source>'
            for source, content in zip(sources, contents, strict=True)
        ]
        reply = self._model.ask(
            [
                SystemMessage(WRITE_ANSWER.format(today=self._today().isoformat())),
                HumanMessage("\n\n".join([*blocks, f"Question: {state['question']}"])),
            ],
            CheckedAnswer,
        )
        answer = reply.answer.strip()
        cited = {int(number) for group in CITATION.findall(answer) for number in group.split(",")}
        # Only retrieved sources are listed, even if the model cites a number that does not exist.
        return {
            "checks": reply.checks,
            "answer": answer,
            "sources": [source for source in sources if source["number"] in cited],
        }


def _number_sources(state: State) -> tuple[list[CitedSource], list[str]]:
    """Number each document once, even with several passages, and the graph last."""
    texts: dict[str, list[str]] = {}
    titles: dict[str, str] = {}
    for passage in state["passages"]:
        titles[passage["source_id"]] = passage["title"]
        texts.setdefault(passage["source_id"], []).append(passage["text"])
    sources = [
        CitedSource(number=number, type="document", title=titles[source_id], source_id=source_id)
        for number, source_id in enumerate(texts, start=1)
    ]
    sources.append(CitedSource(number=len(sources) + 1, type="graph", title="Knowledge graph"))
    contents = ["\n[...]\n".join(passages) for passages in texts.values()]
    return sources, [*contents, _describe(state["facts"])]


def _describe(facts: Facts) -> str:
    if facts["error"]:
        return "The knowledge graph could not be checked."
    if not facts["rows"]:
        return "The graph was checked and has nothing related to the question."
    note = "\nThere are more rows that are not shown." if facts["truncated"] else ""
    rows = json.dumps(facts["rows"], ensure_ascii=False, default=str)
    return f"Query: {facts['query']}\nResult: {rows}{note}"
