"""Errors with messages written for the user.

They extend RuntimeError because the LangGraph server hides the message of custom exceptions.
"""


class DependencyError(RuntimeError):
    """Neo4j, Chroma or Ollama is unavailable. Trying again may work."""


class ConfigurationError(RuntimeError):
    """The services are available but not compatible. Trying again does not help."""
