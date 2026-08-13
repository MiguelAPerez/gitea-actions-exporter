from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    gitea_url: str
    gitea_token: str
    listen_host: str
    listen_port: int
    poll_interval_seconds: float
    run_page_size: int
    run_pages: int
    request_timeout_seconds: float

    @classmethod
    def from_env(cls) -> Settings:
        token = os.getenv("GITEA_ACTIONS_EXPORTER_TOKEN") or os.getenv("GITEA_TOKEN")
        if not token:
            raise RuntimeError(
                "Set GITEA_ACTIONS_EXPORTER_TOKEN (or GITEA_TOKEN) to a Gitea admin API token"
            )
        return cls(
            gitea_url=os.getenv("GITEA_URL", "http://gitea:3000").rstrip("/"),
            gitea_token=token,
            listen_host=os.getenv("GITEA_ACTIONS_EXPORTER_HOST", "0.0.0.0"),
            listen_port=int(os.getenv("GITEA_ACTIONS_EXPORTER_PORT", "9465")),
            poll_interval_seconds=float(
                os.getenv("GITEA_ACTIONS_EXPORTER_POLL_INTERVAL", "60")
            ),
            run_page_size=int(os.getenv("GITEA_ACTIONS_EXPORTER_RUN_PAGE_SIZE", "50")),
            run_pages=int(os.getenv("GITEA_ACTIONS_EXPORTER_RUN_PAGES", "3")),
            request_timeout_seconds=float(
                os.getenv("GITEA_ACTIONS_EXPORTER_TIMEOUT", "30")
            ),
        )
