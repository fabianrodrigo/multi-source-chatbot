from collections.abc import Callable
from datetime import date, datetime
from typing import Annotated
from uuid import uuid4

from fastmcp import FastMCP
from mcp.types import ToolAnnotations
from pydantic import BaseModel, Field, StringConstraints

from mcp_server.clients.knowledge_api import KnowledgeApi
from mcp_server.errors import KnowledgeApiError
from mcp_server.models import Project, ProjectStatus, Severity
from mcp_server.tools.parameters import ProjectName

Description = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=2000),
    Field(description="What happened, with the details given by the user"),
]
# The levels are defined in data/sources/safety-manual.md.
IncidentSeverity = Annotated[
    Severity,
    Field(
        description="low: no injuries and no interruption of the work. "
        "medium: minor injuries, or an interruption of less than one day. "
        "high: serious injuries, structural damage, or an interruption of one day or more."
    ),
]


class IncidentReport(BaseModel):
    incident: str
    project: str
    severity: Severity
    project_status: ProjectStatus | None
    project_put_on_hold: bool


def register(mcp: FastMCP, api: KnowledgeApi, today: Callable[[], date]) -> None:
    @mcp.tool(
        annotations=ToolAnnotations(
            readOnlyHint=False, destructiveHint=False, idempotentHint=False, openWorldHint=False
        )
    )
    def report_incident(
        project: ProjectName, description: Description, severity: IncidentSeverity
    ) -> IncidentReport:
        """Record an incident that happened in a project.

        Each call records a new incident, so never repeat it for the same one. A high severity
        incident also puts the project on hold.
        """
        work = api.get_facts().project(project)
        name = f"INC-{today():%Y%m%d}-{uuid4().hex[:6]}"
        # The safety manual only lets the safety manager resume the work, after an inspection.
        hold = severity == "high" and work.status not in ("on_hold", "completed")
        try:
            _save(api, name, work, description, severity, hold)
        except KnowledgeApiError as error:
            _undo(api, name, error)
            raise
        return IncidentReport(
            incident=name,
            project=work.name,
            severity=severity,
            project_status="on_hold" if hold else work.status,
            project_put_on_hold=hold,
        )


def _save(
    api: KnowledgeApi,
    name: str,
    project: Project,
    description: str,
    severity: Severity,
    hold: bool,
) -> None:
    api.save_node(
        "Incident",
        name,
        {
            "description": description,
            "severity": severity,
            "reported_at": datetime.now().astimezone().isoformat(),
        },
    )
    api.save_relationship("AFFECTS", ("Incident", name), ("Project", project.name))
    if hold:
        api.save_node("Project", project.name, {"status": "on_hold"})


def _undo(api: KnowledgeApi, name: str, cause: KnowledgeApiError) -> None:
    try:
        api.delete_node("Incident", name)
    except KnowledgeApiError as error:
        raise KnowledgeApiError(
            f"{cause}. The incident {name} may be incomplete and must be reviewed."
        ) from error
