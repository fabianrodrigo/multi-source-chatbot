from agent.informational.state import Question
from agent.informational.stores.document_reader import DocumentReader

MAX_PASSAGES = 5


class SearchDocuments:
    def __init__(self, documents: DocumentReader) -> None:
        self._documents = documents

    def __call__(self, state: Question) -> dict:
        return {"passages": self._documents.search(state["question"], MAX_PASSAGES)}
