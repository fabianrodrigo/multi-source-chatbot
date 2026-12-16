"""Node and relationship types accepted in the knowledge graph."""

from datetime import date, datetime
from enum import StrEnum
from typing import Annotated, Any, Literal, Self

from pydantic import (
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)


def collapse_spaces(value: Any) -> Any:
    return " ".join(value.split()) if isinstance(value, str) else value


Name = Annotated[
    str, BeforeValidator(collapse_spaces), StringConstraints(min_length=1, max_length=200)
]


class NodeType(StrEnum):
    CONTRACTOR = "Contractor"
    SKILL = "Skill"
    PROJECT = "Project"
    CLIENT = "Client"
    INCIDENT = "Incident"


class RelationshipType(StrEnum):
    HAS_SKILL = "HAS_SKILL"
    REQUIRES_SKILL = "REQUIRES_SKILL"
    BELONGS_TO = "BELONGS_TO"
    ASSIGNED_TO = "ASSIGNED_TO"
    AFFECTS = "AFFECTS"


# Node types that each relationship connects: (from, to)
RELATIONSHIP_ENDS: dict[RelationshipType, tuple[NodeType, NodeType]] = {
    RelationshipType.HAS_SKILL: (NodeType.CONTRACTOR, NodeType.SKILL),
    RelationshipType.REQUIRES_SKILL: (NodeType.PROJECT, NodeType.SKILL),
    RelationshipType.BELONGS_TO: (NodeType.PROJECT, NodeType.CLIENT),
    RelationshipType.ASSIGNED_TO: (NodeType.CONTRACTOR, NodeType.PROJECT),
    RelationshipType.AFFECTS: (NodeType.INCIDENT, NodeType.PROJECT),
}


class Properties(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ContractorProperties(Properties):
    available: bool | None = None
    hourly_rate: float | None = Field(default=None, ge=0)
    certified_until: date | None = None


class SkillProperties(Properties):
    pass


class ProjectProperties(Properties):
    status: Literal["planned", "active", "on_hold", "completed"] | None = None
    location: str | None = None
    start_date: date | None = None


class ClientProperties(Properties):
    industry: str | None = None


class IncidentProperties(Properties):
    description: str | None = None
    severity: Literal["low", "medium", "high"] | None = None
    reported_at: datetime | None = None


NODE_PROPERTIES: dict[NodeType, type[Properties]] = {
    NodeType.CONTRACTOR: ContractorProperties,
    NodeType.SKILL: SkillProperties,
    NodeType.PROJECT: ProjectProperties,
    NodeType.CLIENT: ClientProperties,
    NodeType.INCIDENT: IncidentProperties,
}

# They change during daily operation, so a source never overwrites their current value.
OPERATIONAL_PROPERTIES: dict[NodeType, set[str]] = {
    NodeType.CONTRACTOR: {"available"},
    NodeType.PROJECT: {"status"},
}


class NodeRef(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: NodeType
    name: Name

    @property
    def key(self) -> str:
        """Identifies the node among those of its type, ignoring case."""
        return self.name.casefold()


class Node(NodeRef):
    # Only the properties that were sent. A null value removes the property.
    properties: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_properties(self) -> Self:
        validated = NODE_PROPERTIES[self.type].model_validate(self.properties)
        self.properties = validated.model_dump(mode="json", exclude_unset=True)
        return self


class NodeUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    properties: dict[str, Any] = Field(default_factory=dict)


class Relationship(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    type: RelationshipType
    from_node: NodeRef = Field(alias="from")
    to_node: NodeRef = Field(alias="to")

    @model_validator(mode="after")
    def validate_ends(self) -> Self:
        expected = RELATIONSHIP_ENDS[self.type]
        if (self.from_node.type, self.to_node.type) != expected:
            raise ValueError(f"{self.type} must go from {expected[0]} to {expected[1]}")
        return self


class StoredNode(Node):
    origins: list[str]


class StoredRelationship(Relationship):
    origins: list[str]


class Graph(BaseModel):
    nodes: list[StoredNode]
    relationships: list[StoredRelationship]
    truncated: bool = Field(description="True when the limit left nodes out")
