import pytest

from gitea_actions_exporter.config import Settings


def test_from_env_uses_defaults(monkeypatch):
    monkeypatch.setenv("GITEA_ACTIONS_EXPORTER_TOKEN", "secret")
    monkeypatch.delenv("GITEA_TOKEN", raising=False)
    monkeypatch.delenv("GITEA_URL", raising=False)

    settings = Settings.from_env()

    assert settings.gitea_url == "http://gitea:3000"
    assert settings.gitea_token == "secret"
    assert settings.listen_port == 9465
    assert settings.poll_interval_seconds == 60.0
    assert settings.run_pages == 3


def test_from_env_falls_back_to_gitea_token(monkeypatch):
    monkeypatch.delenv("GITEA_ACTIONS_EXPORTER_TOKEN", raising=False)
    monkeypatch.setenv("GITEA_TOKEN", "fallback-token")

    settings = Settings.from_env()
    assert settings.gitea_token == "fallback-token"


def test_from_env_requires_token(monkeypatch):
    monkeypatch.delenv("GITEA_ACTIONS_EXPORTER_TOKEN", raising=False)
    monkeypatch.delenv("GITEA_TOKEN", raising=False)

    with pytest.raises(RuntimeError, match="GITEA_ACTIONS_EXPORTER_TOKEN"):
        Settings.from_env()


def test_from_env_strips_trailing_slash_from_url(monkeypatch):
    monkeypatch.setenv("GITEA_ACTIONS_EXPORTER_TOKEN", "secret")
    monkeypatch.setenv("GITEA_URL", "https://gitea.example.com/")

    settings = Settings.from_env()
    assert settings.gitea_url == "https://gitea.example.com"
