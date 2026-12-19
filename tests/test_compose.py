"""Render Compose offline with synthetic values only. Never start a service."""
import json
import os
from pathlib import Path
import shutil
import subprocess

import pytest


@pytest.fixture
def render(tmp_path):
    if not shutil.which("docker") or subprocess.run(
        ["docker", "compose", "version"], capture_output=True
    ).returncode:
        pytest.skip("Docker Compose CLI unavailable")
    for file in Path(__file__).resolve().parents[1].glob("compose.*.yaml"):
        shutil.copy(file, tmp_path)

    def config(name, **settings):
        settings.setdefault("RELEASE_TAG", "v2.0.0")
        settings.setdefault("RELEASE_SHA", "a" * 40)
        result = subprocess.run(
            ["docker", "compose", "--env-file", os.devnull, "-p", "check",
             "-f", "compose.base.yaml", "-f", f"compose.{name}.yaml", "config", "--format", "json"],
            cwd=tmp_path, capture_output=True, text=True, check=True,
            env={"PATH": os.environ["PATH"], "HOME": os.environ["HOME"], **settings},
        )
        return json.loads(result.stdout)["services"]["scraper"]

    return config


@pytest.mark.parametrize("name,port", [("local", "8180"), ("prod", "8080"), ("preview", None)])
def test_environment_isolation(render, name, port):
    service = render(name, APP_ENV="ignored", TRANSMISSION_URL="http://example.invalid",
                     TRANSMISSION_USER="test", TRANSMISSION_PASSWORD="dummy",
                     ANTHROPIC_API_KEY="dummy", UNRELATED="private")
    assert service["init"] and service["healthcheck"]["test"]
    assert service["restart"] == ("unless-stopped" if name == "prod" else "no")
    if name == "prod":
        assert "build" not in service
        assert service["pull_policy"] == "never"
        assert service["image"] == "torrent-web-scraper:" + "a" * 40
    env = service["environment"]
    assert env["APP_ENV"] == name
    assert "UNRELATED" not in env
    assert bool(env.get("ANTHROPIC_API_KEY")) == (name == "prod")
    assert ("TRANSMISSION_PASSWORD" in env) == (name == "prod")
    binding, = service["ports"]
    assert (binding["host_ip"], binding.get("published"), binding["target"]) == ("127.0.0.1", port, 8080)
    data, = [v for v in service["volumes"] if v["target"] == "/data"]
    assert data["source"].endswith(f"/data/{name}")


def test_local_port_override(render):
    assert render("local", LOCAL_PORT="8181")["ports"][0]["published"] == "8181"


def test_missing_transmission_password(render):
    with pytest.raises(subprocess.CalledProcessError) as error:
        render("prod", TRANSMISSION_URL="http://example.invalid", TRANSMISSION_USER="test")
    assert "TRANSMISSION_PASSWORD" in error.value.stderr


def test_prod_port_override(render):
    settings = dict(TRANSMISSION_URL="http://example.invalid", TRANSMISSION_USER="test",
                    TRANSMISSION_PASSWORD="dummy", LOCAL_PORT="8181", PROD_PORT="8082")
    assert render("prod", **settings)["ports"][0]["published"] == "8082"
    assert "published" not in render("preview", **settings)["ports"][0]


@pytest.mark.parametrize("args", [
    ("dev", "up"), ("staging", "up"), ("local", "destroy"),
    ("preview", "dry-run", "-e", "APP_ENV=ignored"),
])
def test_wrapper_rejects_unsupported_actions_before_docker(tmp_path, args):
    script = shutil.copy(Path(__file__).resolve().parents[1] / "server.sh", tmp_path)
    docker = tmp_path / "docker"
    docker.write_text("#!/bin/sh\ntouch called\n")
    docker.chmod(0o755)
    result = subprocess.run([script, *args], cwd=tmp_path, capture_output=True,
                            env={"PATH": f"{tmp_path}:{os.environ['PATH']}", "HOME": str(tmp_path)})
    assert result.returncode != 0
    assert not (tmp_path / "called").exists()


def test_preview_destroy_refuses_linked_data(tmp_path):
    script = shutil.copy(Path(__file__).resolve().parents[1] / "server.sh", tmp_path)
    (tmp_path / "data").symlink_to(tmp_path, target_is_directory=True)
    result = subprocess.run([script, "preview", "destroy"], capture_output=True, text=True)
    assert result.returncode != 0
    assert "심볼릭 링크" in result.stderr
