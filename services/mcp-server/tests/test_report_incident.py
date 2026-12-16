import re

import pytest

INCIDENT = {
    "project": "Harbor Bridge",
    "description": "A worker slipped on the platform.",
    "severity": "medium",
}


def test_records_an_incident(run, company):
    result = run("report_incident", **INCIDENT)

    name = result.pop("incident")
    assert re.fullmatch(r"INC-20261216-[0-9a-f]{6}", name)
    assert result == {
        "project": "Harbor Bridge",
        "severity": "medium",
        "project_status": "active",
        "project_put_on_hold": False,
    }
    saved = company.incidents()[name]
    assert saved["description"] == INCIDENT["description"]
    assert saved["severity"] == "medium"
    assert saved["reported_at"]
    assert saved["affects"] == ["Harbor Bridge"]


def test_each_report_is_a_new_incident(run, company):
    run("report_incident", **INCIDENT)
    run("report_incident", **INCIDENT)

    assert len(company.incidents()) == 2


@pytest.mark.parametrize("project", ["Harbor Bridge", "Riverside Tower"])
def test_a_high_severity_incident_puts_the_project_on_hold(run, company, project):
    result = run("report_incident", **INCIDENT | {"project": project, "severity": "high"})

    assert result["project_put_on_hold"] is True
    assert result["project_status"] == "on_hold"
    assert company.status(project) == "on_hold"


def test_a_completed_project_is_not_put_on_hold(run, company):
    result = run(
        "report_incident", **INCIDENT | {"project": "Sunset Warehouse", "severity": "high"}
    )

    assert result["project_put_on_hold"] is False
    assert company.status("Sunset Warehouse") == "completed"


@pytest.mark.parametrize(
    "change", [{"severity": "critical"}, {"description": "  "}, {"project": "Harbour Bridge"}]
)
def test_rejects_invalid_reports(run_failing, proxy, change):
    run_failing("report_incident", **INCIDENT | change)

    assert proxy.writes == []


@pytest.mark.parametrize("failure", ["Incident", "relationships", "Project"])
def test_a_failure_leaves_no_incident(run_failing, company, proxy, failure):
    proxy.fails = lambda request: request.startswith("PUT") and failure in request

    error = run_failing("report_incident", **INCIDENT | {"severity": "high"})

    assert "not completed" in error
    assert company.incidents() == {}
    assert company.status("Harbor Bridge") == "active"


def test_names_the_incident_that_could_not_be_undone(run_failing, company, proxy):
    proxy.fails = lambda request: "relationships" in request or request.startswith("DELETE")

    error = run_failing("report_incident", **INCIDENT)

    [name] = company.incidents()
    assert f"{name} may be incomplete" in error
