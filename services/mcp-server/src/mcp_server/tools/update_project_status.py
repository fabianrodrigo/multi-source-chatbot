from fastmcp import FastMCP
from mcp.types import ToolAnnotations
from pydantic import BaseModel

from mcp_server.clients.knowledge_api import KnowledgeApi
from mcp_server.models import ProjectStatus
from mcp_server.rules.assignment_rules import MAX_ACTIVE_PROJECTS, exceeds_active_projects
from mcp_server.tools.parameters import ProjectName


class StatusChange(BaseModel):
    project: str
    previous_status: ProjectStatus | None
    status: ProjectStatus
    changed: bool  # False if the project already had this status
    warnings: list[str]


def register(mcp: FastMCP, api: KnowledgeApi) -> None:
    @mcp.tool(
        annotations=ToolAnnotations(
            readOnlyHint=False, destructiveHint=True, idempotentHint=True, openWorldHint=False
        )
    )
    def update_project_status(project: ProjectName, status: ProjectStatus) -> StatusChange:
        """Change the status of a project. The result includes warnings to tell the user."""
        facts = api.get_facts()
        work = facts.project(project)
        previous = work.status
        if previous != status:
            api.save_node("Project", work.name, {"status": status})
        work.status = status
        overloaded = sorted(
            person.name
            for person in facts.contractors.values()
            if status == "active"
            and work.name in person.projects
            and exceeds_active_projects(person, facts)
        )
        return StatusChange(
            project=work.name,
            previous_status=previous,
            status=status,
            changed=previous != status,
            warnings=[
                f"{name} now has more than {MAX_ACTIVE_PROJECTS} active projects, which is the "
                "limit."
                for name in overloaded
            ],
        )
