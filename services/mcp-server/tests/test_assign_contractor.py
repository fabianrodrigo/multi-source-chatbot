from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest

# Without changes to the sample data, this assignment meets every rule.
VALID = {"contractor": "Emma Wilson", "project": "Harbor Bridge"}


def test_assigns_a_contractor(run, company):
    result = run("assign_contractor", **VALID)

    assert result == VALID | {"changed": True}
    assert company.projects_of("Emma Wilson") == {"Harbor Bridge"}


def test_the_assignment_survives_reloading_the_sources(run, company, seed):
    run("assign_contractor", **VALID)

    seed()

    assert company.projects_of("Emma Wilson") == {"Harbor Bridge"}


def test_names_ignore_case_and_spaces(run, company):
    result = run("assign_contractor", contractor=" emma  WILSON ", project="harbor bridge")

    assert result == VALID | {"changed": True}


def test_repeating_an_assignment_changes_nothing(run, proxy):
    run("assign_contractor", **VALID)
    proxy.writes.clear()

    assert run("assign_contractor", **VALID) == VALID | {"changed": False}
    assert proxy.writes == []


@pytest.mark.parametrize(
    ("contractor", "project", "reason"),
    [
        ("David Chen", "Lakeside Clinic", "valid until 2026-11-30"),
        ("Ana Torres", "Riverside Tower", "not available"),
        ("Omar Haddad", "Riverside Tower", "Electrical, HVAC, Scaffolding"),
        ("Emma Wilson", "Sunset Warehouse", "completed"),
    ],
)
def test_rejects_the_examples_in_the_plan(run_failing, proxy, contractor, project, reason):
    error = run_failing("assign_contractor", contractor=contractor, project=project)

    assert error.startswith(f"{contractor} cannot be assigned to {project}:")
    assert reason in error
    assert proxy.writes == []


PERSON = ("Contractor", "Emma Wilson")
WORK = ("Project", "Harbor Bridge")


@pytest.mark.parametrize(
    ("node", "change", "reason"),
    [
        (PERSON, {"available": False}, "not available"),
        (PERSON, {"available": None}, "availability is unknown"),
        (PERSON, {"certified_until": "2026-12-15"}, "valid until 2026-12-15"),
        (PERSON, {"certified_until": None}, "certification date is unknown"),
        (WORK, {"status": "completed"}, "completed"),
        (WORK, {"status": None}, "no status"),
        (WORK, {"start_date": None}, "no start date"),
        (WORK, {"start_date": "2026-12-16"}, "operations manager"),
        (WORK, {"start_date": "2026-12-18"}, "operations manager"),
        # Valid today, but not when the work starts
        (WORK, {"start_date": "2027-06-01"}, "would start on 2027-06-01"),
    ],
)
def test_rejects_each_broken_rule(run_failing, company, proxy, node, change, reason):
    company.change(*node, **change)

    error = run_failing("assign_contractor", **VALID)

    assert reason in error
    assert error.count("\n- ") == 1
    assert proxy.writes == []


@pytest.mark.parametrize(
    ("node", "change"),
    [
        (PERSON, {"certified_until": "2026-12-16"}),
        (WORK, {"start_date": "2026-12-19"}),
        (WORK, {"start_date": "2027-05-31"}),
        (WORK, {"status": "on_hold"}),
    ],
)
def test_accepts_the_limit_of_each_rule(run, company, node, change):
    company.change(*node, **change)

    assert run("assign_contractor", **VALID)["changed"]


def test_rejects_a_contractor_without_the_skills(run_failing, company, proxy):
    company.remove_skill("Emma Wilson", "Welding")

    error = run_failing("assign_contractor", **VALID)

    assert "Painting, Welding" in error
    assert error.count("\n- ") == 1
    assert proxy.writes == []


def test_rejects_a_third_active_project(run_failing, company, proxy):
    company.assign("Emma Wilson", "Central Mall", "Lakeside Clinic")

    error = run_failing("assign_contractor", **VALID)

    assert "Central Mall, Lakeside Clinic" in error
    assert error.count("\n- ") == 1
    assert proxy.writes == []


def test_only_active_projects_count_for_the_limit(run, company):
    company.assign("Emma Wilson", "Central Mall", "Hillside School", "Riverside Tower")

    assert run("assign_contractor", **VALID)["changed"]


def test_returns_every_broken_rule(run_failing, company):
    company.change(*PERSON, available=False, certified_until="2026-01-01")

    assert run_failing("assign_contractor", **VALID).count("\n- ") == 2


@pytest.mark.parametrize(
    ("names", "suggestion"),
    [
        ({"contractor": "Emma Wilsom"}, "Emma Wilson"),
        ({"project": "Harbour Bridge"}, "Harbor Bridge"),
    ],
)
def test_a_typo_creates_nothing(run_failing, proxy, names, suggestion):
    error = run_failing("assign_contractor", **VALID | names)

    assert suggestion in error
    assert proxy.writes == []


def test_simultaneous_assignments_respect_the_limit(mcp_url, company):
    company.assign("Emma Wilson", "Central Mall")
    for project in ("Lakeside Clinic", "Hillside School"):
        company.change("Project", project, status="active")
    company.add_skill("Emma Wilson", "Electrical")
    company.add_skill("Emma Wilson", "Roofing")

    def assign(project: str) -> bool:
        params = {"name": "assign_contractor", "arguments": VALID | {"project": project}}
        response = httpx.post(
            f"{mcp_url}/mcp",
            headers={"Accept": "application/json, text/event-stream"},
            json={"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": params},
            timeout=60,
        )
        return not response.json()["result"]["isError"]

    with ThreadPoolExecutor() as pool:
        results = pool.map(assign, ["Harbor Bridge", "Lakeside Clinic", "Hillside School"])

    assert sum(results) == 1
    assert len(company.projects_of("Emma Wilson")) == 2


def test_explains_that_the_knowledge_api_failed(run_failing, company, proxy):
    proxy.fails = lambda request: request.startswith("PUT")

    error = run_failing("assign_contractor", **VALID)

    assert error == "The action was not completed: the Knowledge API returned an error (503)"
    assert company.projects_of("Emma Wilson") == set()
