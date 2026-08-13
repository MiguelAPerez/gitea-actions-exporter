import pytest
import responses

from gitea_actions_exporter.client import (
    GiteaAPIError,
    GiteaClient,
    parse_timestamp,
    repo_name,
    run_duration_seconds,
    run_outcome,
    runner_labels,
    workflow_name,
)


def test_run_outcome_and_duration_helpers():
    completed = {
        "status": "completed",
        "conclusion": "success",
        "started_at": "2026-01-01T12:00:00Z",
        "completed_at": "2026-01-01T12:05:00Z",
        "repository": {"full_name": "acme/demo"},
        "workflow_id": "build.yml",
        "event": "push",
    }
    assert run_outcome(completed) == "success"
    assert run_duration_seconds(completed) == 300
    assert repo_name(completed) == "acme/demo"
    assert workflow_name(completed) == "build.yml"


def test_run_outcome_in_progress_returns_none():
    assert run_outcome({"status": "in_progress"}) is None
    assert run_outcome({"status": "queued"}) is None


def test_run_outcome_non_completed_status():
    assert run_outcome({"status": "failure"}) == "failure"


def test_run_duration_ignores_invalid_or_epoch_timestamps():
    assert run_duration_seconds({"status": "completed", "started_at": "0001-01-01T00:00:00Z"}) is None
    assert run_duration_seconds({"status": "in_progress"}) is None


def test_repo_name_and_workflow_name_fallbacks():
    assert repo_name({}) == "unknown"
    assert workflow_name({"path": "owner/repo/.github/workflows/ci.yml@refs/heads/main"}) == "ci.yml"
    assert workflow_name({}) == "unknown"


def test_runner_labels_sorts_and_joins():
    runner = {"labels": [{"name": "ubuntu-latest"}, {"name": "linux"}]}
    assert runner_labels(runner) == "linux,ubuntu-latest"
    assert runner_labels({"labels": "invalid"}) == ""


def test_parse_timestamp_handles_z_suffix_and_invalid():
    parsed = parse_timestamp("2026-01-01T12:00:00Z")
    assert parsed is not None
    assert parsed.year == 2026
    assert parse_timestamp("not-a-date") is None
    assert parse_timestamp(None) is None


@responses.activate
def test_client_list_runners():
    responses.add(
        responses.GET,
        "https://gitea.example.com/api/v1/admin/actions/runners",
        json={
            "runners": [
                {
                    "id": 1,
                    "name": "runner-a",
                    "status": "online",
                    "busy": False,
                    "labels": [{"name": "ubuntu-latest"}],
                }
            ],
            "total_count": 1,
        },
        match=[responses.matchers.query_param_matcher({"page": "1", "limit": "50"})],
    )
    client = GiteaClient("https://gitea.example.com", "test-token")
    runners, total = client.list_runners()
    assert total == 1
    assert runners[0]["name"] == "runner-a"


@responses.activate
def test_client_raises_on_http_error():
    responses.add(
        responses.GET,
        "https://gitea.example.com/api/v1/admin/actions/runs",
        status=403,
        body="forbidden",
    )
    client = GiteaClient("https://gitea.example.com", "test-token", timeout=1)
    with pytest.raises(GiteaAPIError, match="403"):
        client.list_runs()


@responses.activate
def test_client_empty_response_returns_empty_items():
    responses.add(
        responses.GET,
        "https://gitea.example.com/api/v1/admin/actions/jobs",
        body="",
    )
    client = GiteaClient("https://gitea.example.com", "test-token")
    jobs, total = client.list_jobs(status="in_progress")
    assert jobs == []
    assert total is None
