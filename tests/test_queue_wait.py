from datetime import datetime, timezone

import pytest
from prometheus_client import REGISTRY

from gitea_actions_exporter import collector as collector_module
from gitea_actions_exporter.collector import ActionsCollector

NOW = 1_800_000_000.0
NOT_STARTED = "1970-01-01T00:00:00Z"


def _iso(timestamp: float) -> str:
    return datetime.fromtimestamp(timestamp, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _job(job_id: int, status: str, label: str, started: float | None = None) -> dict:
    return {
        "id": job_id,
        "status": status,
        "labels": [label],
        "created_at": _iso(NOW - 86_400),
        "started_at": NOT_STARTED if started is None else _iso(started),
    }


class FakeClient:
    def __init__(self) -> None:
        self.jobs: list[dict] = []

    def list_jobs(self, *, page=1, limit=50, status=None, newest_first=False):
        jobs = [j for j in self.jobs if status is None or j["status"] == status]
        jobs.sort(key=lambda j: j["id"], reverse=newest_first)
        return jobs[(page - 1) * limit : page * limit], len(jobs)


class Poller:
    def __init__(self, monkeypatch) -> None:
        self.client = FakeClient()
        self.collector = ActionsCollector(self.client, None)  # type: ignore[arg-type]
        self._monkeypatch = monkeypatch

    def poll(self, at: float, *jobs: dict) -> None:
        self.client.jobs = list(jobs)
        self._monkeypatch.setattr(collector_module.time, "time", lambda: at)
        self.collector._update_queue_wait()


@pytest.fixture
def poller(monkeypatch) -> Poller:
    return Poller(monkeypatch)


def _value(name: str, label: str) -> float | None:
    return REGISTRY.get_sample_value(f"gitea_actions_{name}", {"runs_on": label})


def test_wait_is_timed_from_first_queued_poll(poller):
    label = "wait"
    poller.poll(NOW)
    poller.poll(NOW + 60, _job(1, "queued", label), _job(2, "queued", label))
    poller.poll(NOW + 660, _job(1, "queued", label), _job(2, "queued", label))
    assert _value("jobs_queued", label) == 2
    assert _value("job_oldest_wait_seconds", label) == 600

    running = _job(1, "in_progress", label, started=NOW + 2460)
    poller.poll(NOW + 2470, running)
    poller.poll(NOW + 2530, running)
    assert _value("job_queue_wait_seconds_count", label) == 1
    assert _value("job_queue_wait_seconds_sum", label) == 2400
    assert _value("jobs_queued", label) == 0
    assert _value("job_oldest_wait_seconds", label) == 0


def test_job_blocked_by_needs_is_not_waiting(poller):
    label = "needs"
    poller.poll(NOW)
    poller.poll(NOW + 60, _job(1, "requested", label))
    assert not _value("jobs_queued", label)
    poller.poll(NOW + 3600, _job(1, "completed", label, started=NOW + 3590))
    assert _value("job_queue_wait_seconds_count", label) == 1
    assert _value("job_queue_wait_seconds_sum", label) == 0


def test_job_cancelled_while_queued_is_not_counted(poller):
    label = "cancelled"
    poller.poll(NOW, _job(1, "queued", label))
    poller.poll(NOW + 600, _job(1, "completed", label))
    assert _value("jobs_queued", label) == 0
    assert _value("job_queue_wait_seconds_count", label) == 0


def test_jobs_started_before_the_exporter_are_not_counted(poller):
    label = "startup"
    running = _job(1, "in_progress", label, started=NOW - 500)
    poller.poll(NOW, running)
    poller.poll(NOW + 60, running)
    assert _value("job_queue_wait_seconds_count", label) == 0


def test_long_wait_is_counted_when_many_newer_jobs_exist(poller):
    label = "buried"
    newer = [_job(i, "completed", "other", started=NOW - 10) for i in range(100, 180)]
    poller.poll(NOW, _job(1, "queued", label), *newer)
    poller.poll(NOW + 3000, _job(1, "in_progress", label, started=NOW + 2990), *newer)
    assert _value("job_queue_wait_seconds_sum", label) == 2990
