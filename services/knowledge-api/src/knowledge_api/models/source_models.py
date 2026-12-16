from datetime import datetime
from enum import StrEnum
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from knowledge_api.models.graph_models import Name, Node, Relationship

SourceId = Annotated[str, StringConstraints(pattern=r"^[a-z0-9][a-z0-9-]{0,63}$")]
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200_000)]


class SourceState(StrEnum):
    PENDING = "pending"
    READY = "ready"
    DELETING = "deleting"


class SourceInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: Name
    text: Text
    nodes: list[Node] = Field(default_factory=list)
    relationships: list[Relationship] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_facts(self) -> Self:
        listed = [(node.type, node.key) for node in self.nodes]
        if len(listed) != len(set(listed)):
            raise ValueError("a node is listed more than once")
        for relationship in self.relationships:
            for end in (relationship.from_node, relationship.to_node):
                if (end.type, end.key) not in listed:
                    raise ValueError(f"{end.type} '{end.name}' must be listed in nodes")
        return self


class SourceSummary(BaseModel):
    id: str
    title: str
    state: SourceState
    created_at: datetime
    updated_at: datetime


class Source(SourceSummary):
    text: str
    nodes: list[Node]
    relationships: list[Relationship]
