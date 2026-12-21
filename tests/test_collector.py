import json
from pathlib import Path

import pytest
import responses

from gitea_actions_exporter.client import GiteaClient
from gitea_actions_exporter.collector import ActionsCollector, PollScheduler
from gitea_actions_exporter.config import Settings


@pytest.fixture
def settings() -> Settings:
    return Settings(
        gitea_url="https://gitea.example.com",
        gitea_token="test-token",
        listen_host="127.0.0.1",
        listen_port=9465,
        poll_interval_seconds=60,
        run_page_size=50,
        run_pages=1,
        request_timeout_seconds=5,
    )


def _register_queue_mocks(base_url: str) -> None:
    for params in (
        {"page": "1", "limit": "50", "status": "queued"},
        {"page": "1", "limit": "50", "status": "in_progress"},
        {"page": "1", "limit": "50", "sort": "id", "order": "desc"},
    ):
        responses.add(
            responses.GET,
            f"{base_url}/api/v1/admin/actions/jobs",
            json={"jobs": [], "total_count": 0},
            match=[responses.matchers.query_param_matcher(params)],
        )


def _register_base_mocks(base_url: str) -> None:
    _register_queue_mocks(base_url)
    responses.add(
        responses.GET,
        f"{base_url}/api/v1/admin/actions/runners",
        json={
            "runners": [
                {
                    "id": 1,
                    "name": "runner-a",
                    "status": "online",
                    "busy": True,
                    "labels": [{"name": "ubuntu-latest"}],
                }
            ],
            "total_count": 1,
        },
    )
    responses.add(
        responses.GET,
        f"{base_url}/api/v1/admin/actions/runs",
        json={"workflow_runs": [], "total_count": 0},
        match=[responses.matchers.query_param_matcher({"page": "1", "limit": "1", "status": "in_progress"})],
    )
    responses.add(
        responses.GET,
        f"{base_url}/api/v1/admin/actions/runs",
        json={"workflow_runs": [], "total_count": 2},
        match=[responses.matchers.query_param_matcher({"page": "1", "limit": "1", "status": "queued"})],
    )
    responses.add(
        responses.GET,
        f"{base_url}/api/v1/admin/actions/runs",
        json={"workflow_runs": [], "total_count": 1},
        match=[responses.matchers.query_param_matcher({"page": "1", "limit": "1", "status": "waiting"})],
    )
    responses.add(
        responses.GET,
        f"{base_url}/api/v1/admin/actions/jobs",
        json={"jobs": [], "total_count": 3},
        match=[responses.matchers.query_param_matcher({"page": "1", "limit": "1", "status": "in_progress"})],
    )


def _metric_values(name: str) -> list[float]:
    from prometheus_client import REGISTRY

    values = []
    for metric in REGISTRY.collect():
        for sample in metric.samples:
            if sample.name == name:
                values.append(sample.value)
    return values


@responses.activate
def test_collector_scrape(settings: Settings):
    base_url = settings.gitea_url
    _register_base_mocks(base_url)
    responses.add(
        responses.GET,
        f"{base_url}/api/v1/admin/actions/runs",
        json={
            "workflow_runs": [
                {
                    "id": 99,
                    "status": "completed",
                    "conclusion": "success",
                    "event": "push",
                    "repository": {"full_name": "acme/demo"},
                    "workflow_id": "ci.yml",
                    "started_at": "2026-01-01T12:00:00Z",
                    "completed_at": "2026-01-01T12:01:00Z",
                }
            ],
            "total_count": 1,
        },
        match=[responses.matchers.query_param_matcher({"page": "1", "limit": "50"})],
    )

    collector = ActionsCollector(GiteaClient(base_url, settings.gitea_token), settings)
    collector.scrape_once()
    collector.scrape_once()

    assert _metric_values("gitea_actions_runners_online") == [1.0]
    assert _metric_values("gitea_actions_runners_busy") == [1.0]
    assert _metric_values("gitea_actions_runs_queued") == [3.0]
    assert _metric_values("gitea_actions_jobs_active") == [3.0]
    assert _metric_values("gitea_actions_exporter_scrape_success") == [1.0]


@responses.activate
def test_collector_counts_new_completions_on_second_scrape(settings: Settings):
    base_url = settings.gitea_url
    _register_base_mocks(base_url)
    responses.add(
        responses.GET,
        f"{base_url}/api/v1/admin/actions/runs",
        json={"workflow_runs": [], "total_count": 0},
        match=[responses.matchers.query_param_matcher({"page": "1", "limit": "50"})],
    )

    collector = ActionsCollector(GiteaClient(base_url, settings.gitea_token), settings)
    collector.scrape_once()
    assert _metric_values("gitea_actions_runs_completed_total") == []

    responses.reset()
    _register_base_mocks(base_url)
    responses.add(
        responses.GET,
        f"{base_url}/api/v1/admin/actions/runs",
        json={
            "workflow_runs": [
                {
                    "id": 101,
                    "status": "completed",
                    "conclusion": "success",
                    "event": "push",
                    "repository": {"full_name": "acme/demo"},
                    "workflow_id": "ci.yml",
                    "started_at": "2026-01-01T12:00:00Z",
                    "completed_at": "2026-01-01T12:01:00Z",
                }
            ],
            "total_count": 1,
        },
        match=[responses.matchers.query_param_matcher({"page": "1", "limit": "50"})],
    )

    collector.scrape_once()
    assert _metric_values("gitea_actions_runs_completed_total") == [1.0]


@responses.activate
def test_collector_marks_scrape_failed_on_api_error(settings: Settings):
    responses.add(
        responses.GET,
        f"{settings.gitea_url}/api/v1/admin/actions/runners",
        status=500,
        body="error",
    )

    collector = ActionsCollector(GiteaClient(settings.gitea_url, settings.gitea_token), settings)
    with pytest.raises(Exception):
        collector.scrape_once()

    assert _metric_values("gitea_actions_exporter_scrape_success") == [0.0]


def _register_runners(base_url: str, runners: list[dict]) -> None:
    responses.add(
        responses.GET,
        f"{base_url}/api/v1/admin/actions/runners",
        json={"runners": runners, "total_count": len(runners)},
    )


def _register_recent_runs(base_url: str) -> None:
    _register_queue_mocks(base_url)
    responses.add(
        responses.GET,
        f"{base_url}/api/v1/admin/actions/runs",
        json={"workflow_runs": [], "total_count": 0},
        match=[responses.matchers.query_param_matcher({"page": "1", "limit": "50"})],
    )


@responses.activate
def test_collector_removes_stale_runner_metrics(settings: Settings):
    base_url = settings.gitea_url
    _register_runners(
        base_url,
        [
            {"id": 1, "name": "runner-a", "status": "online", "busy": False, "labels": []},
            {"id": 2, "name": "runner-b", "status": "online", "busy": False, "labels": []},
        ],
    )
    responses.add(
        responses.GET,
        f"{base_url}/api/v1/admin/actions/runs",
        json={"workflow_runs": [], "total_count": 0},
        match=[responses.matchers.query_param_matcher({"page": "1", "limit": "1", "status": "in_progress"})],
    )
    responses.add(
        responses.GET,
        f"{base_url}/api/v1/admin/actions/runs",
        json={"workflow_runs": [], "total_count": 0},
        match=[responses.matchers.query_param_matcher({"page": "1", "limit": "1", "status": "queued"})],
    )
    responses.add(
        responses.GET,
        f"{base_url}/api/v1/admin/actions/runs",
        json={"workflow_runs": [], "total_count": 0},
        match=[responses.matchers.query_param_matcher({"page": "1", "limit": "1", "status": "waiting"})],
    )
    responses.add(
        responses.GET,
        f"{base_url}/api/v1/admin/actions/jobs",
        json={"jobs": [], "total_count": 0},
        match=[responses.matchers.query_param_matcher({"page": "1", "limit": "1", "status": "in_progress"})],
    )
    _register_recent_runs(base_url)

    collector = ActionsCollector(GiteaClient(base_url, settings.gitea_token), settings)
    collector.scrape_once()
    assert _metric_values("gitea_actions_runners_online") == [2.0]

    responses.reset()
    _register_runners(
        base_url,
        [{"id": 1, "name": "runner-a", "status": "online", "busy": False, "labels": []}],
    )
    responses.add(
        responses.GET,
        f"{base_url}/api/v1/admin/actions/runs",
        json={"workflow_runs": [], "total_count": 0},
        match=[responses.matchers.query_param_matcher({"page": "1", "limit": "1", "status": "in_progress"})],
    )
    responses.add(
        responses.GET,
        f"{base_url}/api/v1/admin/actions/runs",
        json={"workflow_runs": [], "total_count": 0},
        match=[responses.matchers.query_param_matcher({"page": "1", "limit": "1", "status": "queued"})],
    )
    responses.add(
        responses.GET,
        f"{base_url}/api/v1/admin/actions/runs",
        json={"workflow_runs": [], "total_count": 0},
        match=[responses.matchers.query_param_matcher({"page": "1", "limit": "1", "status": "waiting"})],
    )
    responses.add(
        responses.GET,
        f"{base_url}/api/v1/admin/actions/jobs",
        json={"jobs": [], "total_count": 0},
        match=[responses.matchers.query_param_matcher({"page": "1", "limit": "1", "status": "in_progress"})],
    )
    _register_recent_runs(base_url)

    collector.scrape_once()
    assert _metric_values("gitea_actions_runners_online") == [1.0]


def test_poll_scheduler_runs_at_least_one_scrape():
    calls: list[str] = []

    class FakeCollector:
        def scrape_once(self) -> None:
            calls.append("scrape")

    fast_settings = Settings(
        gitea_url="https://gitea.example.com",
        gitea_token="test-token",
        listen_host="127.0.0.1",
        listen_port=9465,
        poll_interval_seconds=0.01,
        run_page_size=50,
        run_pages=1,
        request_timeout_seconds=5,
    )
    scheduler = PollScheduler(FakeCollector(), fast_settings)  # type: ignore[arg-type]
    scheduler.start()
    scheduler.stop()
    assert calls


def test_fixture_decoding():
    fixture = Path(__file__).parent / "fixtures" / "runs.json"
    data = json.loads(fixture.read_text())
    assert data["workflow_runs"][0]["id"] == 42
    assert data["workflow_runs"][0]["repository"]["full_name"] == "acme/sample"
