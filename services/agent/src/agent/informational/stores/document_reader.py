import chromadb
import httpx
import ollama
from langchain_ollama import OllamaEmbeddings

from agent.config import Settings
from agent.errors import ConfigurationError, DependencyError
from agent.informational.state import Passage

# Both names are defined by the Knowledge API, which creates the collection.
COLLECTION = "documents"
MODEL_KEY = "embeddings_model"
TIMEOUT = 60


class DocumentReader:
    def __init__(self, settings: Settings) -> None:
        self._address = (settings.chroma_host, settings.chroma_port)
        self._model = settings.embeddings_model
        self._embeddings = OllamaEmbeddings(
            base_url=settings.embeddings_base_url,
            model=settings.embeddings_model,
            client_kwargs={"timeout": TIMEOUT},
        )

    def search(self, text: str, limit: int) -> list[Passage]:
        """Return the passages closest in meaning to a text."""
        vector = self._embed(text)
        collection = self._collection()
        if collection is None:
            return []
        try:
            found = collection.query(query_embeddings=[vector], n_results=limit)
        except Exception as error:
            raise DependencyError(f"Chroma is unavailable ({type(error).__name__})") from error
        return [
            Passage(source_id=data["source_id"], title=data["title"], text=document)
            for document, data in zip(found["documents"][0], found["metadatas"][0], strict=True)
        ]

    def _embed(self, text: str) -> list[float]:
        try:
            return self._embeddings.embed_query(text)
        except ollama.ResponseError as error:
            raise ConfigurationError(f"Ollama rejected the request: {error.error}") from error
        except (ConnectionError, httpx.TransportError) as error:
            raise DependencyError(f"Ollama is unavailable ({type(error).__name__})") from error

    def _collection(self) -> chromadb.Collection | None:
        """Return None if no document has been loaded yet."""
        host, port = self._address
        try:
            client = chromadb.HttpClient(host=host, port=port)
            collection = client.get_collection(COLLECTION, embedding_function=None)
        except chromadb.errors.NotFoundError:
            return None
        except Exception as error:
            raise DependencyError(f"Chroma is unavailable ({type(error).__name__})") from error
        stored_model = (collection.metadata or {}).get(MODEL_KEY)
        if stored_model != self._model:
            raise ConfigurationError(
                f"Chroma has vectors from '{stored_model}', not from '{self._model}'"
            )
        return collection
