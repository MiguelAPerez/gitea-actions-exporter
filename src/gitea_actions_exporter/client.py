from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

import requests


class GiteaAPIError(Exception):
    pass


class GiteaClient:
    def __init__(
        self,
        base_url: str,
        token: str,
        *,
        timeout: float = 30.0,
        session: requests.Session | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.session = session or requests.Session()
        self.session.headers.update(
            {
                "Authorization": f"token {token}",
                "Accept": "application/json",
            }
        )

    def _get(self, path: str, *, params: dict[str, Any] | None = None) -> Any:
        response = self.session.get(
            f"{self.base_url}{path}",
            params=params,
            timeout=self.timeout,
        )
        if response.status_code >= 400:
            raise GiteaAPIError(
                f"GET {path} failed ({response.status_code}): {response.text[:300]}"
            )
        if not response.content:
            return {}
        return response.json()

    def list_runners(self, *, page: int = 1, limit: int = 50) -> tuple[list[dict], int | None]:
        data = self._get(
            "/api/v1/admin/actions/runners",
            params={"page": page, "limit": limit},
        )
        return _items(data, "runners"), _total_count(data)

    def list_runs(
        self,
        *,
        page: int = 1,
        limit: int = 50,
        status: str | None = None,
    ) -> tuple[list[dict], int | None]:
        params: dict[str, Any] = {"page": page, "limit": limit}
        if status:
            params["status"] = status
        data = self._get("/api/v1/admin/actions/runs", params=params)
        return _items(data, "workflow_runs"), _total_count(data)

    def list_jobs(
        self,
        *,
        page: int = 1,
        limit: int = 50,
        status: str | None = None,
        newest_first: bool = False,
    ) -> tuple[list[dict], int | None]:
        params: dict[str, Any] = {"page": page, "limit": limit}
        if status:
            params["status"] = status
        if newest_first:
            params["sort"] = "id"
            params["order"] = "desc"
        data = self._get("/api/v1/admin/actions/jobs", params=params)
        return _items(data, "jobs"), _total_count(data)


def _items(data: Any, key: str) -> list[dict]:
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        value = data.get(key)
        if isinstance(value, list):
            return value
    return []


def _total_count(data: Any) -> int | None:
    if isinstance(data, dict):
        total = data.get("total_count")
        if isinstance(total, int):
            return total
    return None


def parse_timestamp(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed


def run_duration_seconds(run: dict) -> float | None:
    if run.get("status") != "completed":
        return None
    started = parse_timestamp(run.get("started_at"))
    ended = parse_timestamp(run.get("completed_at")) or parse_timestamp(run.get("updated_at"))
    if not started or not ended:
        return None
    if started.year < 2001:
        return None
    duration = (ended - started).total_seconds()
    return max(0.0, duration)


def run_outcome(run: dict) -> str | None:
    status = (run.get("status") or "").lower()
    if status in {"queued", "waiting", "in_progress", "pending"}:
        return None
    if status == "completed":
        return (run.get("conclusion") or "unknown").lower()
    return status or "unknown"


def repo_name(run: dict) -> str:
    repository = run.get("repository") or {}
    if isinstance(repository, dict):
        full_name = repository.get("full_name")
        if isinstance(full_name, str) and full_name:
            return full_name
    return "unknown"


def workflow_name(run: dict) -> str:
    workflow_id = run.get("workflow_id")
    if isinstance(workflow_id, str) and workflow_id:
        return workflow_id
    path = run.get("path") or ""
    if "@" in path:
        path = path.split("@", 1)[0]
    if "/" in path:
        return path.rsplit("/", 1)[-1]
    return path or "unknown"


def job_started_at(job: dict) -> float | None:
    started = parse_timestamp(job.get("started_at"))
    # Gitea reports 1970 for a job that has not started.
    if started is None or started.year < 2001:
        return None
    return started.timestamp()


def job_runs_on(job: dict) -> str:
    labels = job.get("labels")
    if not isinstance(labels, list):
        return "unknown"
    return ",".join(sorted(str(label) for label in labels if label)) or "unknown"


def runner_labels(runner: dict) -> str:
    labels = runner.get("labels") or []
    if not isinstance(labels, list):
        return ""
    names = []
    for label in labels:
        if isinstance(label, dict):
            name = label.get("name")
            if isinstance(name, str) and name:
                names.append(name)
    return ",".join(sorted(names))
