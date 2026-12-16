"""Reads and writes the knowledge graph in Neo4j.

Types are inserted in the queries as text because Cypher cannot receive them as parameters. They
always come from the enums in graph_models, never from free text.
"""

import json
from datetime import UTC, datetime
from typing import Any

from neo4j import Driver, ManagedTransaction

from knowledge_api.models.graph_models import (
    OPERATIONAL_PROPERTIES,
    Graph,
    Node,
    NodeRef,
    NodeType,
    Relationship,
    StoredNode,
    StoredRelationship,
)
from knowledge_api.models.source_models import Source, SourceInput, SourceState, SourceSummary

# Origin of the facts written through the node and relationship endpoints
ACTION = "action"

ADD_ORIGIN = """
SET {0}.origins = CASE WHEN $origin IN {0}.origins THEN {0}.origins ELSE {0}.origins + $origin END
"""


class GraphStore:
    def __init__(self, driver: Driver) -> None:
        self._driver = driver

    def check(self) -> None:
        self._driver.verify_connectivity()

    def create_constraints(self) -> None:
        for node_type in NodeType:
            self._driver.execute_query(
                f"CREATE CONSTRAINT {node_type.lower()}_key IF NOT EXISTS "
                f"FOR (n:{node_type}) REQUIRE n.key IS UNIQUE"
            )
        self._driver.execute_query(
            "CREATE CONSTRAINT source_id IF NOT EXISTS FOR (s:Source) REQUIRE s.id IS UNIQUE"
        )

    # Sources

    def list_sources(self) -> list[SourceSummary]:
        records = self._driver.execute_query(
            "MATCH (s:Source) RETURN s {.id, .title, .state, .created_at, .updated_at} AS source "
            "ORDER BY s.title, s.id"
        ).records
        return [SourceSummary(**record["source"]) for record in records]

    def get_source(self, source_id: str) -> Source | None:
        records = self._driver.execute_query(
            "MATCH (s:Source {id: $id}) RETURN properties(s) AS source", id=source_id
        ).records
        if not records:
            return None
        data = records[0]["source"]
        return Source(**(data | json.loads(data["facts"])))

    def save_source(self, source_id: str, source: SourceInput) -> bool:
        """Save the source as pending and replace its facts. Return whether it is new."""
        with self._driver.session() as session:
            return session.execute_write(_save_source, source_id, source)

    def set_source_state(self, source_id: str, state: SourceState) -> bool:
        """Return whether the source exists."""
        records = self._driver.execute_query(
            "MATCH (s:Source {id: $id}) SET s.state = $state RETURN s.id",
            id=source_id,
            state=state,
        ).records
        return bool(records)

    def delete_source(self, source_id: str) -> None:
        with self._driver.session() as session:
            session.execute_write(_delete_source, source_id)

    # Nodes and relationships

    def save_node(self, node: Node) -> tuple[StoredNode, bool]:
        """Create or update a node as an action. Return it and whether it is new."""
        with self._driver.session() as session:
            return session.execute_write(_save_node, node, ACTION)

    def delete_node(self, node: NodeRef) -> bool:
        """Delete a node and its relationships. Return whether it existed."""
        summary = self._driver.execute_query(
            f"MATCH (n:{node.type} {{key: $key}}) DETACH DELETE n", key=node.key
        ).summary
        return summary.counters.nodes_deleted > 0

    def save_relationship(
        self, relationship: Relationship
    ) -> tuple[StoredRelationship, bool] | None:
        """Create a relationship as an action. Return None if one of its nodes does not exist."""
        with self._driver.session() as session:
            return session.execute_write(_save_relationship, relationship, ACTION)

    def delete_relationship(self, relationship: Relationship) -> bool:
        """Return whether the relationship existed."""
        summary = self._driver.execute_query(
            f"MATCH {_relationship_pattern(relationship)} DELETE r", **_end_keys(relationship)
        ).summary
        return summary.counters.relationships_deleted > 0

    def get_graph(self, types: list[NodeType], limit: int) -> Graph:
        # One extra node tells whether the limit left any out.
        records = self._driver.execute_query(
            """
            MATCH (n) WHERE any(label IN labels(n) WHERE label IN $types)
            WITH n ORDER BY labels(n)[0], n.key LIMIT $limit
            RETURN elementId(n) AS id, labels(n)[0] AS type, properties(n) AS data
            """,
            types=types,
            limit=limit + 1,
        ).records
        shown = {record["id"]: _stored_node(record) for record in records[:limit]}
        relationships = self._driver.execute_query(
            """
            MATCH (a)-[r]->(b) WHERE elementId(a) IN $ids AND elementId(b) IN $ids
            RETURN type(r) AS type, elementId(a) AS start, elementId(b) AS end, r.origins AS origins
            ORDER BY type, a.key, b.key
            """,
            ids=list(shown),
        ).records
        return Graph(
            nodes=list(shown.values()),
            relationships=[
                StoredRelationship(
                    type=record["type"],
                    from_node=_ref(shown[record["start"]]),
                    to_node=_ref(shown[record["end"]]),
                    origins=record["origins"],
                )
                for record in relationships
            ],
            truncated=len(records) > limit,
        )


def _save_source(tx: ManagedTransaction, source_id: str, source: SourceInput) -> bool:
    facts = source.model_dump(mode="json", by_alias=True, include={"nodes", "relationships"})
    summary = tx.run(
        """
        MERGE (s:Source {id: $id})
        ON CREATE SET s.created_at = $now
        SET s.title = $title, s.text = $text, s.facts = $facts, s.state = $state,
            s.updated_at = $now
        """,
        id=source_id,
        title=source.title,
        text=source.text,
        facts=json.dumps(facts),
        state=SourceState.PENDING,
        now=datetime.now(UTC).isoformat(),
    ).consume()
    # Remove the origin everywhere, add it back to the current facts, and delete what is left over.
    _remove_origin(tx, source_id)
    for node in source.nodes:
        _save_node(tx, node, source_id)
    for relationship in source.relationships:
        _save_relationship(tx, relationship, source_id)
    _delete_facts_without_origin(tx)
    return summary.counters.nodes_created > 0


def _delete_source(tx: ManagedTransaction, source_id: str) -> None:
    _remove_origin(tx, source_id)
    _delete_facts_without_origin(tx)
    tx.run("MATCH (s:Source {id: $id}) DELETE s", id=source_id).consume()


def _remove_origin(tx: ManagedTransaction, origin: str) -> None:
    for match, item in (("()-[x]->()", "x"), ("(x)", "x")):
        tx.run(
            f"MATCH {match} WHERE $origin IN {item}.origins "
            f"SET {item}.origins = [value IN {item}.origins WHERE value <> $origin]",
            origin=origin,
        ).consume()


def _delete_facts_without_origin(tx: ManagedTransaction) -> None:
    tx.run("MATCH ()-[r]->() WHERE r.origins = [] DELETE r").consume()
    tx.run("MATCH (n) WHERE n.origins = [] DETACH DELETE n").consume()


def _save_node(tx: ManagedTransaction, node: Node, origin: str) -> tuple[StoredNode, bool]:
    properties = dict(node.properties)
    keep_current = ""
    initial = {}
    if origin != ACTION:
        for name in OPERATIONAL_PROPERTIES.get(node.type, set()) & properties.keys():
            initial[name] = properties.pop(name)
            keep_current += f"SET n.{name} = coalesce(n.{name}, $initial.{name})\n"
    result = tx.run(
        f"""
        MERGE (n:{node.type} {{key: $key}})
        ON CREATE SET n.name = $name, n.origins = []
        SET n += $properties
        {keep_current}
        {ADD_ORIGIN.format("n")}
        RETURN $type AS type, properties(n) AS data
        """,
        type=node.type,
        key=node.key,
        name=node.name,
        properties=properties,
        initial=initial,
        origin=origin,
    )
    stored = _stored_node(result.single(strict=True))
    return stored, result.consume().counters.nodes_created > 0


def _save_relationship(
    tx: ManagedTransaction, relationship: Relationship, origin: str
) -> tuple[StoredRelationship, bool] | None:
    # The origin is also added to both nodes, so a relationship never outlives them.
    start, end = relationship.from_node, relationship.to_node
    result = tx.run(
        f"""
        MATCH (a:{start.type} {{key: $start_key}}), (b:{end.type} {{key: $end_key}})
        MERGE (a)-[r:{relationship.type}]->(b)
        ON CREATE SET r.origins = []
        {ADD_ORIGIN.format("r")}
        {ADD_ORIGIN.format("a")}
        {ADD_ORIGIN.format("b")}
        RETURN a.name AS start, b.name AS end, r.origins AS origins
        """,
        origin=origin,
        **_end_keys(relationship),
    )
    record = result.single()
    if record is None:
        return None
    stored = StoredRelationship(
        type=relationship.type,
        from_node=NodeRef(type=start.type, name=record["start"]),
        to_node=NodeRef(type=end.type, name=record["end"]),
        origins=record["origins"],
    )
    return stored, result.consume().counters.relationships_created > 0


def _relationship_pattern(relationship: Relationship) -> str:
    return (
        f"(:{relationship.from_node.type} {{key: $start_key}})"
        f"-[r:{relationship.type}]->"
        f"(:{relationship.to_node.type} {{key: $end_key}})"
    )


def _end_keys(relationship: Relationship) -> dict[str, str]:
    return {"start_key": relationship.from_node.key, "end_key": relationship.to_node.key}


def _ref(node: NodeRef) -> NodeRef:
    return NodeRef(type=node.type, name=node.name)


def _stored_node(record: Any) -> StoredNode:
    data = dict(record["data"])
    data.pop("key")
    return StoredNode(
        type=record["type"], name=data.pop("name"), origins=data.pop("origins"), properties=data
    )
