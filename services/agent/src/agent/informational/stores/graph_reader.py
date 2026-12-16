from typing import Any

from neo4j import READ_ACCESS, GraphDatabase, NotificationMinimumSeverity, Query
from neo4j.exceptions import AuthError, ClientError, DriverError, Neo4jError

from agent.config import Settings
from agent.errors import ConfigurationError, DependencyError

CONNECTION_TIMEOUT = 5
QUERY_TIMEOUT = 10


class QueryError(Exception):
    """Neo4j rejected the query."""


class GraphReader:
    def __init__(self, settings: Settings) -> None:
        self._driver = GraphDatabase.driver(
            settings.neo4j_uri,
            auth=(settings.neo4j_user, settings.neo4j_password),
            connection_timeout=CONNECTION_TIMEOUT,
            connection_acquisition_timeout=CONNECTION_TIMEOUT,
            notifications_min_severity=NotificationMinimumSeverity.OFF,
        )

    def skill_names(self) -> list[str]:
        rows, _ = self.run("MATCH (s:Skill) RETURN s.name AS name ORDER BY name", limit=200)
        return [row["name"] for row in rows]

    def run(self, query: str, limit: int) -> tuple[list[dict[str, Any]], bool]:
        """Run a query and return its first rows, and whether there were more.

        Neo4j rejects any change to the data in sessions with read access.
        """
        try:
            with self._driver.session(default_access_mode=READ_ACCESS) as session:
                # One extra row tells whether the limit left any out.
                records = session.run(Query(query, timeout=QUERY_TIMEOUT)).fetch(limit + 1)
        except AuthError as error:
            raise ConfigurationError("Neo4j rejected the user or password") from error
        except ClientError as error:
            raise QueryError(error.message) from error
        except (DriverError, Neo4jError) as error:
            raise DependencyError(f"Neo4j is unavailable ({type(error).__name__})") from error
        return [record.data() for record in records[:limit]], len(records) > limit
