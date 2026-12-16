"""Conditions to assign a contractor to a project.

They come from data/sources/assignment-policy.md and certification-policy.md. If one of those
documents changes, this file must change too.
"""

from datetime import date, timedelta

from mcp_server.models import Contractor, Facts, Project

MAX_ACTIVE_PROJECTS = 2
APPROVAL_PERIOD = timedelta(days=2)


def find_problems(contractor: Contractor, project: Project, facts: Facts, today: date) -> list[str]:
    """Return every reason why the contractor cannot be assigned to the project."""
    checks = (
        _check_project(project, today),
        _check_availability(contractor),
        _check_skills(contractor, project),
        _check_certification(contractor, project, today),
        _check_active_projects(contractor, project, facts),
    )
    return [problem for problem in checks if problem]


def exceeds_active_projects(contractor: Contractor, facts: Facts) -> bool:
    return len(facts.active_projects(contractor)) > MAX_ACTIVE_PROJECTS


def _check_project(project: Project, today: date) -> str | None:
    if project.status is None:
        return "The project has no status."
    if project.status == "completed":
        return "The project is completed."
    if project.start_date is None:
        return "The project has no start date."
    if today <= project.start_date <= today + APPROVAL_PERIOD:
        return (
            f"The work starts on {project.start_date}. Changes this close to the start need the "
            "approval of the operations manager, which cannot be given here."
        )
    return None


def _check_availability(contractor: Contractor) -> str | None:
    if contractor.available is None:
        return "The contractor's availability is unknown."
    return None if contractor.available else "The contractor is not available."


def _check_skills(contractor: Contractor, project: Project) -> str | None:
    if contractor.skills & project.required_skills:
        return None
    required = ", ".join(sorted(project.required_skills)) or "none recorded"
    return f"The contractor has none of the skills that the project requires: {required}."


def _check_certification(contractor: Contractor, project: Project, today: date) -> str | None:
    if contractor.certified_until is None:
        return "The contractor's certification date is unknown."
    # In a project that has already started, a new contractor would start today.
    first_day = max(today, project.start_date or today)
    if contractor.certified_until >= first_day:
        return None
    return (
        f"The contractor's certification is valid until {contractor.certified_until}, "
        f"and the work would start on {first_day}."
    )


def _check_active_projects(contractor: Contractor, project: Project, facts: Facts) -> str | None:
    active = facts.active_projects(contractor)
    if project.status != "active" or len(active) < MAX_ACTIVE_PROJECTS:
        return None
    return (
        f"The contractor already has {len(active)} active projects, and the limit is "
        f"{MAX_ACTIVE_PROJECTS}: {', '.join(sorted(active))}."
    )
