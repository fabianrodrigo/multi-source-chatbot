"""Splits texts, computes their embeddings and stores them in Chroma."""

import time
from dataclasses import dataclass

import chromadb
import httpx
import ollama
from langchain_ollama import OllamaEmbeddings
from langchain_text_splitters import Language, RecursiveCharacterTextSplitter

from knowledge_api.errors import DependencyError

COLLECTION = "documents"
MODEL_KEY = "embeddings_model"
CHUNK_SIZE = 1000
CHUNK_OVERLAP = 150
HEALTH_TIMEOUT = 5
EMBEDDINGS_TIMEOUT = 120
ATTEMPTS = 3


@dataclass(frozen=True)
class Chunk:
    text: str
    vector: list[float]


class VectorStore:
    def __init__(
        self, chroma_host: str, chroma_port: int, embeddings_url: str, embeddings_model: str
    ) -> None:
        self._chroma_address = (chroma_host, chroma_port)
        self._embeddings_url = embeddings_url
        self._embeddings_model = embeddings_model
        self._embeddings = OllamaEmbeddings(
            base_url=embeddings_url,
            model=embeddings_model,
            client_kwargs={"timeout": EMBEDDINGS_TIMEOUT},
        )
        self._splitter = RecursiveCharacterTextSplitter.from_language(
            Language.MARKDOWN, chunk_size=CHUNK_SIZE, chunk_overlap=CHUNK_OVERLAP
        )
        self._client: chromadb.ClientAPI | None = None

    def check_chroma(self) -> None:
        try:
            self._chroma().heartbeat()
        except Exception as error:
            raise _chroma_error(error) from error

    def check_embeddings(self) -> None:
        try:
            client = ollama.Client(host=self._embeddings_url, timeout=HEALTH_TIMEOUT)
            installed = [item.model for item in client.list().models]
        except (ConnectionError, httpx.HTTPError, ollama.ResponseError) as error:
            raise DependencyError(f"Ollama is unavailable ({type(error).__name__})") from error
        model = self._embeddings_model
        if model not in installed and f"{model}:latest" not in installed:
            raise DependencyError(f"Ollama does not have the model '{model}'")

    def prepare(self, text: str) -> list[Chunk]:
        """Split a text and compute its embeddings, without storing anything."""
        texts = self._splitter.split_text(text)
        return [Chunk(text, vector) for text, vector in zip(texts, self._embed(texts), strict=True)]

    def replace(self, source_id: str, version: str, title: str, chunks: list[Chunk]) -> None:
        """Store the chunks of a source, then delete those of its previous versions."""
        try:
            collection = self._collection()
            collection.upsert(
                ids=[f"{source_id}:{version}:{position}" for position in range(len(chunks))],
                documents=[chunk.text for chunk in chunks],
                embeddings=[chunk.vector for chunk in chunks],
                metadatas=[
                    {
                        "source_id": source_id,
                        "version": version,
                        "title": title,
                        "position": position,
                    }
                    for position in range(len(chunks))
                ],
            )
            collection.delete(
                where={"$and": [{"source_id": source_id}, {"version": {"$ne": version}}]}
            )
        except DependencyError:
            raise
        except Exception as error:
            raise _chroma_error(error) from error

    def delete(self, source_id: str) -> None:
        try:
            self._collection().delete(where={"source_id": source_id})
        except DependencyError:
            raise
        except Exception as error:
            raise _chroma_error(error) from error

    def _embed(self, texts: list[str]) -> list[list[float]]:
        for attempt in range(1, ATTEMPTS + 1):
            try:
                return self._embeddings.embed_documents(texts)
            except ollama.ResponseError as error:
                raise DependencyError(f"Ollama rejected the request: {error.error}") from error
            except (ConnectionError, httpx.TransportError) as error:
                if attempt == ATTEMPTS:
                    raise DependencyError(
                        f"Ollama is unavailable ({type(error).__name__})"
                    ) from error
                time.sleep(attempt)
        raise AssertionError("unreachable")

    def _chroma(self) -> chromadb.ClientAPI:
        # HttpClient connects when it is created, so it waits until it is needed.
        if self._client is None:
            host, port = self._chroma_address
            self._client = chromadb.HttpClient(host=host, port=port)
        return self._client

    def _collection(self) -> chromadb.Collection:
        collection = self._chroma().get_or_create_collection(
            COLLECTION,
            metadata={MODEL_KEY: self._embeddings_model},
            configuration={"hnsw": {"space": "cosine"}},
            embedding_function=None,
        )
        stored_model = (collection.metadata or {}).get(MODEL_KEY)
        if stored_model != self._embeddings_model:
            raise DependencyError(
                f"Chroma has vectors from '{stored_model}', not from '{self._embeddings_model}'. "
                "Delete the collection and load all sources again."
            )
        return collection


def _chroma_error(error: Exception) -> DependencyError:
    return DependencyError(f"Chroma is unavailable ({type(error).__name__})")
