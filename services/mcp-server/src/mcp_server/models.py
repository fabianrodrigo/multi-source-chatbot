from datetime import date
from difflib import get_close_matches
from typing import Literal

from pydantic import BaseModel, Field

from mcp_server.errors import NotFoundError

ProjectStatus = Literal["planned", "active", "on_hold", "completed"]
Severity = Literal["low", "medium", "high"]


class Contractor(BaseModel):
    name: str
    available: bool | None = None
    certified_until: date | None = None
    skills: set[str] = Field(default_factory=set)
    projects: set[str] = Field(default_factory=set)


class Project(BaseModel):
    name: str
    status: ProjectStatus | None = None
    start_date: date | None = None
    required_skills: set[str] = Field(default_factory=set)


class Facts(BaseModel):
    """Current contractors and projects, by name."""

    contractors: dict[str, Contractor]
    projects: dict[str, Project]

    def contractor(self, name: str) -> Contractor:
        return _find(self.contractors, name, "contractor")

    def project(self, name: str) -> Project:
        return _find(self.projects, name, "project")

    def active_projects(self, contractor: Contractor) -> set[str]:
        return {name for name in contractor.projects if self.projects[name].status == "active"}


def _find[Item](items: dict[str, Item], name: str, kind: str) -> Item:
    # The Knowledge API identifies names in the same way.
    names = {existing.casefold(): existing for existing in items}
    key = " ".join(name.split()).casefold()
    if key in names:
        return items[names[key]]
    closest = [names[match] for match in get_close_matches(key, names)]
    suggestion = f" The closest names are: {', '.join(closest)}." if closest else ""
    raise NotFoundError(f"There is no {kind} named '{name}'.{suggestion}")
