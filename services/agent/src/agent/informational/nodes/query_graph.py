from collections.abc import Callable
from datetime import date

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from pydantic import BaseModel, ValidationError

from agent.informational.prompts import FIX_QUERY, WRITE_QUERY
from agent.informational.state import Facts, Question
from agent.informational.stores.graph_reader import GraphReader, QueryError
from agent.llm import LanguageModel

MAX_ROWS = 50
ATTEMPTS = 2


class GraphQuery(BaseModel):
    query: str


class QueryGraph:
    """Asks the model for a Cypher query and runs it. A rejected query is corrected once."""

    def __init__(self, model: LanguageModel, graph: GraphReader, today: Callable[[], date]) -> None:
        self._model = model
        self._graph = graph
        self._today = today

    def __call__(self, state: Question) -> dict:
        prompt = WRITE_QUERY.format(
            skills=", ".join(self._graph.skill_names()) or "none", today=self._today().isoformat()
        )
        messages = [SystemMessage(prompt), HumanMessage(state["question"])]
        query = ""
        for _ in range(ATTEMPTS):
            reply = self._model.ask(messages, schema=GraphQuery.model_json_schema())
            try:
                query = GraphQuery.model_validate_json(reply).query
                rows, truncated = self._graph.run(query, MAX_ROWS)
            except ValidationError:
                # The reply reached the length limit, so its JSON is incomplete.
                error = "The query is too long"
                messages.append(HumanMessage(FIX_QUERY.format(error=error)))
            except QueryError as rejected:
                error = str(rejected)
                messages += [AIMessage(reply), HumanMessage(FIX_QUERY.format(error=error))]
            else:
                return {"facts": Facts(query=query, rows=rows, truncated=truncated, error=None)}
        return {"facts": Facts(query=query, rows=[], truncated=False, error=error)}
