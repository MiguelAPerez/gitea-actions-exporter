from __future__ import annotations

from prometheus_client import Counter, Gauge, Histogram

SCRAPE_SUCCESS = Gauge(
    "gitea_actions_exporter_scrape_success",
    "1 if the last Gitea API scrape succeeded",
)
SCRAPE_DURATION_SECONDS = Gauge(
    "gitea_actions_exporter_scrape_duration_seconds",
    "Duration of the last Gitea API scrape",
)
LAST_SCRAPE_TIMESTAMP = Gauge(
    "gitea_actions_exporter_last_scrape_timestamp_seconds",
    "Unix timestamp of the last successful scrape",
)

RUNS_ACTIVE = Gauge(
    "gitea_actions_runs_active",
    "Workflow runs currently in progress",
)
RUNS_QUEUED = Gauge(
    "gitea_actions_runs_queued",
    "Workflow runs queued or waiting",
)
JOBS_ACTIVE = Gauge(
    "gitea_actions_jobs_active",
    "Workflow jobs currently in progress",
)
JOBS_QUEUED = Gauge(
    "gitea_actions_jobs_queued",
    "Jobs waiting for a free runner (excludes jobs held back by needs)",
    ["runs_on"],
)
JOB_OLDEST_WAIT_SECONDS = Gauge(
    "gitea_actions_job_oldest_wait_seconds",
    "How long the longest-waiting queued job has waited so far",
    ["runs_on"],
)
JOB_QUEUE_WAIT_SECONDS = Histogram(
    "gitea_actions_job_queue_wait_seconds",
    "Time a job waited for a free runner before it started",
    ["runs_on"],
    buckets=(60, 120, 300, 600, 900, 1200, 1800, 2700, 3600, 5400, 7200),
)
RUNNERS_ONLINE = Gauge(
    "gitea_actions_runners_online",
    "Registered Gitea Actions runners that are online",
)
RUNNERS_BUSY = Gauge(
    "gitea_actions_runners_busy",
    "Registered Gitea Actions runners marked busy",
)

RUNNER_ONLINE = Gauge(
    "gitea_actions_runner_online",
    "1 if the runner is online",
    ["runner", "labels"],
)
RUNNER_BUSY = Gauge(
    "gitea_actions_runner_busy",
    "1 if the runner is busy",
    ["runner", "labels"],
)

RUNS_COMPLETED_TOTAL = Counter(
    "gitea_actions_runs_completed_total",
    "Workflow runs completed since exporter start",
    ["status", "repo", "event"],
)
RUN_DURATION_SECONDS = Histogram(
    "gitea_actions_run_duration_seconds",
    "Completed workflow run duration",
    ["repo", "workflow", "status"],
    buckets=(5, 15, 30, 60, 120, 300, 600, 1200, 1800, 3600, 7200),
)
