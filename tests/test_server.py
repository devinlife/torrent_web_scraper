import os
import shutil
import subprocess
from pathlib import Path

import pytest

# Stands in for `docker compose`: `up --wait` fails like an unhealthy container, `port` prints FAKE_PORT or fails.
FAKE_DOCKER = """#!/bin/bash
args=" $* "
if [[ $args == *" up "* ]]; then [[ $args != *" --wait "* || $FAKE_HEALTHY == 1 ]]; exit; fi
if [[ $args == *" port "* ]]; then [[ -n $FAKE_PORT ]] && echo "$FAKE_PORT"; exit; fi
"""


@pytest.fixture
def preview(tmp_path):
    """Runs a copy of server.sh in tmp_path (its ./data is tmp_path/data) with the fake docker first on PATH."""
    shutil.copy(Path(__file__).parent.parent / "server.sh", tmp_path)
    (tmp_path / "bin").mkdir()
    (tmp_path / "bin" / "docker").write_text(FAKE_DOCKER)
    (tmp_path / "bin" / "docker").chmod(0o755)

    def run(command, healthy, port):
        env = {**os.environ, "PATH": f"{tmp_path / 'bin'}:{os.environ['PATH']}",
               "FAKE_HEALTHY": "1" if healthy else "0", "FAKE_PORT": port}
        return subprocess.run(["bash", str(tmp_path / "server.sh"), "preview", command],
                              env=env, capture_output=True, text=True, timeout=30)

    return run


@pytest.mark.parametrize("command", ["up", "reset"])
def test_preview_prints_url_only_when_ready(preview, command):
    ok = preview(command, healthy=True, port="127.0.0.1:55001")
    assert ok.returncode == 0 and "http://127.0.0.1:55001" in ok.stdout

    for unready in (preview(command, healthy=False, port="127.0.0.1:55001"),  # healthcheck never passed
                    preview(command, healthy=True, port="")):  # the container is gone by the port lookup
        assert unready.returncode != 0
        assert "http" not in unready.stdout
