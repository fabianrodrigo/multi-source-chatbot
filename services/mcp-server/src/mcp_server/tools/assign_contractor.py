from collections.abc import Callable
from datetime import date

from fastmcp import FastMCP
from mcp.types import ToolAnnotations
from pydantic import BaseModel

from mcp_server.clients.knowledge_api import KnowledgeApi
from mcp_server.errors import RejectedActionError
from mcp_server.rules.assignment_rules import find_problems
from mcp_server.tools.parameters import ContractorName, ProjectName


class Assignment(BaseModel):
    contractor: str
    project: str
    changed: bool  # False if the contractor was already assigned


def register(mcp: FastMCP, api: KnowledgeApi, today: Callable[[], date]) -> None:
    @mcp.tool(
        annotations=ToolAnnotations(
            readOnlyHint=False, destructiveHint=False, idempotentHint=True, openWorldHint=False
        )
    )
    def assign_contractor(contractor: ContractorName, project: ProjectName) -> Assignment:
        """Assign a contractor to a project.

        The assignment is rejected, with the reasons, if it breaks a company rule about
        availability, skills, certification or number of active projects.
        """
        facts = api.get_facts()
        person, work = facts.contractor(contractor), facts.project(project)
        if work.name in person.projects:
            return Assignment(contractor=person.name, project=work.name, changed=False)
        if problems := find_problems(person, work, facts, today()):
            reasons = "\n".join(f"- {problem}" for problem in problems)
            raise RejectedActionError(
                f"{person.name} cannot be assigned to {work.name}:\n{reasons}"
            )
        api.save_relationship("ASSIGNED_TO", ("Contractor", person.name), ("Project", work.name))
        return Assignment(contractor=person.name, project=work.name, changed=True)
