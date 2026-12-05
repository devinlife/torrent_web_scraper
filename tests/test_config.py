import importlib

import pytest

from app import config


@pytest.mark.parametrize("env, name, dry, label", [
    ("dev", "", True, "dev"),
    ("preview", "feat-x", True, "preview feat-x"),
    ("preview", "", True, "preview"),
    ("prod", "ignored", False, "prod"),
])
def test_env_sets_dry_run_and_label(monkeypatch, env, name, dry, label):
    monkeypatch.setenv("APP_ENV", env)
    monkeypatch.setenv("PREVIEW_NAME", name)
    try:
        c = importlib.reload(config)
        assert (c.DRY_RUN, c.ENV_LABEL) == (dry, label)
    finally:
        monkeypatch.undo()
        importlib.reload(config)


def test_unknown_env_refuses_to_start(monkeypatch):
    monkeypatch.setenv("APP_ENV", "staging")
    try:
        with pytest.raises(RuntimeError):
            importlib.reload(config)
    finally:
        monkeypatch.undo()
        importlib.reload(config)
