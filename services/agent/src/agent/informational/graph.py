"""Answers questions with documents and the knowledge graph.

Both searches always run, in parallel, so there is no routing between them.
"""

from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import RetryPolicy

from agent.config import Settings
from agent.errors import DependencyError
from agent.informational.nodes.query_graph import QueryGraph
from agent.informational.nodes.search_documents import SearchDocuments
from agent.informational.nodes.write_answer import WriteAnswer
from agent.informational.state import Answer, Question, State
from agent.informational.stores.document_reader import DocumentReader
from agent.informational.stores.graph_reader import GraphReader
from agent.llm import LanguageModel

RETRY = RetryPolicy(max_attempts=3, initial_interval=1, retry_on=DependencyError)


def create_graph(settings: Settings) -> CompiledStateGraph:
    model = LanguageModel(settings)
    builder = StateGraph(State, input_schema=Question, output_schema=Answer)
    builder.add_node(
        "search_documents", SearchDocuments(DocumentReader(settings)), retry_policy=RETRY
    )
    builder.add_node(
        "query_graph",
        QueryGraph(model, GraphReader(settings), settings.today),
        retry_policy=RETRY,
    )
    builder.add_node("write_answer", WriteAnswer(model, settings.today), retry_policy=RETRY)
    builder.add_edge(START, "search_documents")
    builder.add_edge(START, "query_graph")
    builder.add_edge(["search_documents", "query_graph"], "write_answer")
    builder.add_edge("write_answer", END)
    return builder.compile(name="informational")
