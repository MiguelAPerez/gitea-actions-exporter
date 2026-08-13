from __future__ import annotations

import logging
import signal
from threading import Event

from prometheus_client import start_http_server

from .collector import ActionsCollector, PollScheduler
from .config import Settings
from .client import GiteaClient


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    settings = Settings.from_env()
    client = GiteaClient(
        settings.gitea_url,
        settings.gitea_token,
        timeout=settings.request_timeout_seconds,
    )
    collector = ActionsCollector(client, settings)
    scheduler = PollScheduler(collector, settings)

    start_http_server(settings.listen_port, addr=settings.listen_host)
    logging.info(
        "gitea-actions-exporter listening on %s:%s (poll=%ss, gitea=%s)",
        settings.listen_host,
        settings.listen_port,
        settings.poll_interval_seconds,
        settings.gitea_url,
    )

    scheduler.start()
    try:
        collector.scrape_once()
    except Exception:
        logging.warning("Initial scrape failed; metrics will retry on schedule")

    def _shutdown(_signum, _frame) -> None:
        scheduler.stop()
        stop_event.set()

    stop_event = Event()
    signal.signal(signal.SIGTERM, _shutdown)
    signal.signal(signal.SIGINT, _shutdown)
    stop_event.wait()


if __name__ == "__main__":
    main()
