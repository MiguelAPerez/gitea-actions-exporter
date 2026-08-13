# gitea-actions-exporter

Prometheus exporter for Gitea Actions workflow runs, jobs, and runners.

Polls the Gitea Admin API and exposes metrics for dashboards and alerting.

## Metrics

| Metric | Type | Description |
|--------|------|-------------|
| `gitea_actions_runs_active` | gauge | Runs in progress |
| `gitea_actions_runs_queued` | gauge | Queued + waiting runs |
| `gitea_actions_jobs_active` | gauge | Jobs in progress |
| `gitea_actions_runners_online` | gauge | Online runners |
| `gitea_actions_runners_busy` | gauge | Busy runners |
| `gitea_actions_runner_online{runner,labels}` | gauge | Per-runner online state |
| `gitea_actions_runner_busy{runner,labels}` | gauge | Per-runner busy state |
| `gitea_actions_runs_completed_total{status,repo,event}` | counter | New completions since exporter start |
| `gitea_actions_run_duration_seconds{repo,workflow,status}` | histogram | Completed run durations |
| `gitea_actions_exporter_scrape_success` | gauge | Last scrape health |

## Configuration

| Variable | Default | Description |
|----------|---------|-------------|
| `GITEA_URL` | `http://gitea:3000` | Gitea base URL |
| `GITEA_ACTIONS_EXPORTER_TOKEN` | — | Admin API token (falls back to `GITEA_TOKEN`) |
| `GITEA_ACTIONS_EXPORTER_PORT` | `9465` | Metrics HTTP port |
| `GITEA_ACTIONS_EXPORTER_POLL_INTERVAL` | `60` | Seconds between API polls |
| `GITEA_ACTIONS_EXPORTER_RUN_PAGES` | `3` | Recent run pages scanned per scrape |
| `GITEA_ACTIONS_EXPORTER_RUN_PAGE_SIZE` | `50` | Runs per page |

## Local development

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
export GITEA_URL=https://gitea.example.com
export GITEA_ACTIONS_EXPORTER_TOKEN=your-admin-token
PYTHONPATH=src python -m gitea_actions_exporter
curl localhost:9465/metrics
pytest
```

## Docker

```bash
docker build -t gitea-actions-exporter:local .
docker run --rm -p 9465:9465 \
  -e GITEA_URL=https://gitea.example.com \
  -e GITEA_ACTIONS_EXPORTER_TOKEN=$TOKEN \
  gitea-actions-exporter:local
```

Published images are on GitHub Container Registry:

```bash
docker pull ghcr.io/miguelaperez/gitea-actions-exporter:latest
```

Create a release by pushing a version tag (for example `v0.1.0`). That triggers the Release workflow, which publishes the image and creates a GitHub release.

## Prometheus

Scrape the exporter on `/metrics` (default port `9465`). Example scrape config:

```yaml
scrape_configs:
  - job_name: gitea-actions-exporter
    static_configs:
      - targets: ['gitea-actions-exporter:9465']
```
