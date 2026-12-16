"""Errors whose message is sent to the agent. Any other error is hidden and only logged."""

from fastmcp.exceptions import ToolError


class NotFoundError(ToolError):
    """The contractor or project does not exist."""


class RejectedActionError(ToolError):
    """The action breaks a business rule."""


class KnowledgeApiError(ToolError):
    """The Knowledge API is unavailable or rejected the request."""
