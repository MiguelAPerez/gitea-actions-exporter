from __future__ import annotations

import logging
import time
from threading import Event, Thread

from .client import (
    GiteaClient,
    repo_name,
    run_duration_seconds,
    run_outcome,
    runner_labels,
    workflow_name,
)
from .config import Settings
from . import metrics

logger = logging.getLogger(__name__)


class ActionsCollector:
    def __init__(self, client: GiteaClient, settings: Settings) -> None:
        self.client = client
        self.settings = settings
        self._seen_run_ids: set[int] = set()
        self._known_runner_keys: set[tuple[str, str]] = set()
        self._runs_initialized = False

    def scrape_once(self) -> None:
        started = time.monotonic()
        try:
            self._update_runners()
            self._update_run_counts()
            self._update_jobs()
            self._update_recent_runs()
            metrics.SCRAPE_SUCCESS.set(1)
            metrics.LAST_SCRAPE_TIMESTAMP.set(time.time())
        except Exception:
            metrics.SCRAPE_SUCCESS.set(0)
            logger.exception("Gitea Actions scrape failed")
            raise
        finally:
            metrics.SCRAPE_DURATION_SECONDS.set(time.monotonic() - started)

    def _update_runners(self) -> None:
        runners: list[dict] = []
        page = 1
        while page <= 10:
            batch, total = self.client.list_runners(page=page, limit=50)
            runners.extend(batch)
            if len(batch) < 50:
                break
            if total is not None and len(runners) >= total:
                break
            page += 1

        online = 0
        busy = 0
        current_keys: set[tuple[str, str]] = set()
        for runner in runners:
            name = str(runner.get("name") or runner.get("id") or "unknown")
            labels = runner_labels(runner)
            key = (name, labels)
            current_keys.add(key)
            status = str(runner.get("status") or "").lower()
            is_online = status in {"online", "active", "idle"}
            is_busy = bool(runner.get("busy"))
            metrics.RUNNER_ONLINE.labels(runner=name, labels=labels).set(1 if is_online else 0)
            metrics.RUNNER_BUSY.labels(runner=name, labels=labels).set(1 if is_busy else 0)
            if is_online:
                online += 1
            if is_busy:
                busy += 1

        for stale in self._known_runner_keys - current_keys:
            metrics.RUNNER_ONLINE.remove(*stale)
            metrics.RUNNER_BUSY.remove(*stale)
        self._known_runner_keys = current_keys

        metrics.RUNNERS_ONLINE.set(online)
        metrics.RUNNERS_BUSY.set(busy)

    def _count_runs(self, status: str) -> int:
        _, total = self.client.list_runs(
            page=1,
            limit=1,
            status=status,
        )
        return total or 0

    def _update_run_counts(self) -> None:
        in_progress = self._count_runs("in_progress")
        queued = self._count_runs("queued") + self._count_runs("waiting")
        metrics.RUNS_ACTIVE.set(in_progress)
        metrics.RUNS_QUEUED.set(queued)

    def _update_jobs(self) -> None:
        _, total = self.client.list_jobs(page=1, limit=1, status="in_progress")
        metrics.JOBS_ACTIVE.set(total or 0)

    def _update_recent_runs(self) -> None:
        seed_only = not self._runs_initialized
        for page in range(1, self.settings.run_pages + 1):
            runs, _ = self.client.list_runs(
                page=page,
                limit=self.settings.run_page_size,
            )
            if not runs:
                break
            for run in runs:
                run_id = run.get("id")
                if not isinstance(run_id, int):
                    continue
                outcome = run_outcome(run)
                if outcome is None or run_id in self._seen_run_ids:
                    continue
                self._seen_run_ids.add(run_id)
                if seed_only:
                    continue
                repo = repo_name(run)
                event = str(run.get("event") or "unknown")
                metrics.RUNS_COMPLETED_TOTAL.labels(
                    status=outcome,
                    repo=repo,
                    event=event,
                ).inc()
                duration = run_duration_seconds(run)
                if duration is not None:
                    metrics.RUN_DURATION_SECONDS.labels(
                        repo=repo,
                        workflow=workflow_name(run),
                        status=outcome,
                    ).observe(duration)
            if len(runs) < self.settings.run_page_size:
                break
        self._runs_initialized = True


class PollScheduler:
    def __init__(self, collector: ActionsCollector, settings: Settings) -> None:
        self.collector = collector
        self.settings = settings
        self._stop = Event()
        self._thread: Thread | None = None

    def start(self) -> None:
        self._thread = Thread(target=self._run, name="gitea-actions-scraper", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=self.settings.request_timeout_seconds + 5)

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                self.collector.scrape_once()
            except Exception:
                pass
            if self._stop.wait(self.settings.poll_interval_seconds):
                break
