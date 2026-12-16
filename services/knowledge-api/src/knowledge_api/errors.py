class NotFoundError(Exception):
    """The requested source, node or relationship does not exist."""


class DependencyError(Exception):
    """Neo4j, Chroma or Ollama is unavailable or cannot do what was requested."""
