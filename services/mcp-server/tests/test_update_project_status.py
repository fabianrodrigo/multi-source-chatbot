import pytest


@pytest.mark.parametrize("status", ["planned", "active", "on_hold", "completed"])
def test_accepts_any_status(run, company, status):
    previous = company.status("Harbor Bridge")

    result = run("update_project_status", project="harbor bridge", status=status)

    assert result == {
        "project": "Harbor Bridge",
        "previous_status": previous,
        "status": status,
        "changed": status != previous,
        "warnings": [],
    }
    assert company.status("Harbor Bridge") == status


def test_the_status_survives_reloading_the_sources(run, company, seed):
    run("update_project_status", project="Harbor Bridge", status="completed")

    seed()

    assert company.status("Harbor Bridge") == "completed"


def test_the_same_status_writes_nothing(run, proxy):
    result = run("update_project_status", project="Harbor Bridge", status="active")

    assert result["changed"] is False
    assert proxy.writes == []


def test_rejects_an_unknown_status(run_failing, proxy):
    error = run_failing("update_project_status", project="Harbor Bridge", status="paused")

    assert "'planned', 'active', 'on_hold' or 'completed'" in error
    assert proxy.writes == []


def test_a_typo_does_not_create_a_project(run_failing, company, proxy):
    projects = company.names("Project")

    error = run_failing("update_project_status", project="Harbour Bridge", status="completed")

    assert "Harbor Bridge" in error
    assert proxy.writes == []
    assert company.names("Project") == projects


def test_warns_about_contractors_over_the_limit(run, company):
    company.assign("Omar Haddad", "Harbor Bridge", "Hillside School")

    result = run("update_project_status", project="Hillside School", status="active")

    [warning] = result["warnings"]
    assert "Omar Haddad" in warning
    assert company.status("Hillside School") == "active"
