import importlib

import pytest

from app import config


@pytest.mark.parametrize("env, name, dry, label", [
    ("local", "", True, "local"),
    ("preview", "feat-x", True, "preview feat-x"),
    ("preview", "", True, "preview"),
    ("prod", "ignored", False, "prod"),
])
def test_env_sets_dry_run_and_label(monkeypatch, env, name, dry, label):
    monkeypatch.setenv("APP_ENV", env)
    monkeypatch.setenv("PREVIEW_NAME", name)
    monkeypatch.setenv("TRANSMISSION_URL", "http://example.invalid/transmission")
    monkeypatch.setenv("TRANSMISSION_USER", "test")
    monkeypatch.setenv("TRANSMISSION_PASSWORD", "dummy")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "dummy")
    try:
        c = importlib.reload(config)
        assert c.DOCTOR_ENABLED == (not dry)
        assert bool(c.TRANSMISSION_PASSWORD) == (not dry)
        assert (c.DRY_RUN, c.ENV_LABEL) == (dry, label)
    finally:
        monkeypatch.undo()
        importlib.reload(config)


@pytest.mark.parametrize("env", ["dev", "staging"])
def test_unknown_env_refuses_to_start(monkeypatch, env):
    monkeypatch.setenv("APP_ENV", env)
    try:
        with pytest.raises(RuntimeError):
            importlib.reload(config)
    finally:
        monkeypatch.undo()
        importlib.reload(config)


@pytest.mark.parametrize("key", ["TRANSMISSION_URL", "TRANSMISSION_USER", "TRANSMISSION_PASSWORD"])
def test_required_rejects_blank_values(monkeypatch, key):
    monkeypatch.setenv("TRANSMISSION_URL", "http://example.invalid")
    monkeypatch.setenv("TRANSMISSION_USER", "test")
    monkeypatch.setenv("TRANSMISSION_PASSWORD", "dummy")
    monkeypatch.setenv(key, "  ")
    with pytest.raises(RuntimeError, match=key):
        config.transmission_settings()


def test_invalid_url_does_not_disclose_credentials(monkeypatch):
    monkeypatch.setenv("TRANSMISSION_URL", "http://test:dummy@example.invalid")
    with pytest.raises(RuntimeError, match="^Invalid TRANSMISSION_URL$"):
        config.transmission_settings()
