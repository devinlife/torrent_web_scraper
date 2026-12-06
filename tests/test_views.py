import json
import os
import sqlite3
import subprocess
import sys
import threading
from datetime import datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest
import yaml

from app.views import ago, dt, dur, logmark, templates

NOW = datetime(2026, 10, 18, 20, 0, 0)


def test_dt():
    assert dt(None) == "-"
    assert ">10-18 19:23</time>" in dt("2026-10-18T19:23:10", NOW)
    assert 'datetime="2026-10-18T19:23:10"' in dt("2026-10-18T19:23:10", NOW)
    assert ">10-17 09:05<" in dt(datetime(2026, 10, 17, 9, 5), NOW)
    assert ">2025-01-02 03:04<" in dt("2025-01-02T03:04:00", NOW)


def test_ago():
    assert ago(None) == "-"
    assert ago("2026-10-18T19:59:30", NOW) == "방금"
    assert ago("2026-10-18T19:23:00", NOW) == "37분 전"
    assert ago(datetime(2026, 10, 18, 22, 30), NOW) == "2시간 후"
    assert ago("2026-10-15T20:00:00", NOW) == "3일 전"


def test_dur():
    assert dur("2026-10-18T19:23:10", "2026-10-18T19:35:40") == "12분 30초"
    assert dur("2026-10-18T19:23:10", "2026-10-18T19:23:55") == "45초"
    assert dur("2026-10-18T19:23:10", None) == "실행 중"


def test_go():
    from app.views import go
    assert go("/").headers["location"] == "/"
    assert go("/", msg="interval").headers["location"] == "/?msg=interval"
    assert go("/p", "이미 있음 & x").headers["location"] == "/p?error=%EC%9D%B4%EB%AF%B8+%EC%9E%88%EC%9D%8C+%26+x"


def test_logmark():
    out = logmark("site a: /b -> 3 posts\nsite <x>: /b FAIL timeout & reset\ndone: status=ok")
    assert out == ('site a: /b -&gt; 3 posts\n<mark class="log-bad">site &lt;x&gt;: /b FAIL timeout &amp; reset</mark>\n'
                   'done: status=ok')
    assert logmark(None) == ""
    assert "<mark" not in logmark("FAILED_X errors")  # whole words only


def test_sites_page_url_changes(tmp_path):
    import asyncio
    import json
    from types import SimpleNamespace
    from unittest import mock

    from app import db
    from app.main import sites

    conn = db.connect(tmp_path / "app.db")
    db.add_url_change(conn, 1, "https://a1.com", "https://a2.com", "domain_probe")
    for n in range(7):
        db.add_url_change(conn, 1, f"https://x{n}.com", f"https://x{n + 1}.com", "redirect")
    req = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(db=conn)))
    with mock.patch("app.main.page", lambda req, tpl, **ctx: ctx):
        ctx = asyncio.run(sites(req))
    assert len(ctx["changes"][1]) == 5 and ctx["changes"][1][0]["total"] == 8 and 2 not in ctx["changes"]
    assert ctx["changes"][1][0]["changed_at"] >= ctx["recent"]
    html = templates.get_template("sites.html").render(request=SimpleNamespace(url=SimpleNamespace(path="/sites")), **ctx)
    assert html.count("URL 자동 변경 8건") == 1 and "x6.com → x7.com · 리다이렉트" in html and html.count("→ x") == 5
    assert "자동 변경됨" in html


def test_healthz(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from app import config, db
    from app.main import app

    monkeypatch.setattr(config, "APP_ENV", "preview")
    conn = db.connect(tmp_path / "app.db")
    monkeypatch.setattr(app.state, "db", conn, raising=False)
    client = TestClient(app)  # no `with`: the lifespan would start the browser and the scheduler

    res = client.get("/healthz")
    assert res.status_code == 200
    assert res.json() == {"ok": True, "env": "preview", "db": "ok", "last_run": None}

    old, new = db.create_run(conn), db.create_run(conn)
    db.finish_run(conn, new, "error", 0, 0, "site down")  # a failed crawl is not a failed container
    db.finish_run(conn, old, "ok", 1, 1, "")
    conn.execute("UPDATE runs SET started=? WHERE id=?", ("2026-12-01T10:00:00", new))
    statements = []
    conn.set_trace_callback(statements.append)
    # the probe polls forever: reading any other column of runs (the log above all) fails the query
    conn.set_authorizer(lambda action, table, column, *_: sqlite3.SQLITE_DENY if action == sqlite3.SQLITE_READ
                        and table == "runs" and column not in ("id", "status", "started") else sqlite3.SQLITE_OK)
    res = client.get("/healthz")
    conn.set_authorizer(None)
    conn.set_trace_callback(None)
    assert res.status_code == 200
    assert res.json() == {"ok": True, "env": "preview", "db": "ok",
                          "last_run": {"id": new, "status": "error", "started": "2026-12-01T10:00:00"}}
    assert len(statements) == 1

    conn.close()
    res = client.get("/healthz")
    assert res.status_code == 503
    body = res.json()
    assert body == {"ok": False, "env": "preview", "db": "error"}  # no path or error text leaks
    # the 503 schema clients see in /openapi.json describes exactly this body
    spec = app.openapi()
    ref = spec["paths"]["/healthz"]["get"]["responses"]["503"]["content"]["application/json"]["schema"]["$ref"]
    schema = spec["components"]["schemas"][ref.rsplit("/", 1)[1]]
    assert set(schema["required"]) == set(schema["properties"]) == set(body)
    for key, value in body.items():
        prop = schema["properties"][key]
        assert prop["type"] == {bool: "boolean", str: "string"}[type(value)] and prop.get("const", value) == value, key


class _Stub(BaseHTTPRequestHandler):
    """Answers a path with `server.status[path]` (404 if absent); an absolute-form (proxied) request gets 200."""

    def do_GET(self):
        self.server.seen.append(self.path)
        self.send_response(200 if self.path.startswith("http://") else self.server.status.get(self.path, 404))
        self.end_headers()

    def log_message(self, *args):
        pass


@pytest.mark.parametrize(("manifest", "paths"), [("compose.yaml", ["/healthz"]),
                                                 ("compose.preview.yaml", ["/healthz", "/"])])
def test_compose_healthcheck_probes_local_app(manifest, paths):
    """Runs the healthcheck compose actually uses against a stand-in app that is also the configured proxy."""
    from app.main import app

    root = Path(__file__).parent.parent
    service = yaml.safe_load((root / manifest).read_text())["services"]["scraper"]
    healthcheck = service["healthcheck"]
    assert not healthcheck.get("disable")
    probe = healthcheck["test"]
    assert probe[:3] == ["CMD", "python", "-c"]
    assert not {"command", "entrypoint"} & service.keys()  # so the Dockerfile CMD is the listener
    cmd = next(line for line in (root / "Dockerfile").read_text().splitlines() if line.startswith("CMD "))
    argv = json.loads(cmd.removeprefix("CMD "))
    listener = f"127.0.0.1:{argv[argv.index('--port') + 1]}"
    assert listener in probe[3]
    assert set(paths) <= {r.path for r in app.routes if "GET" in getattr(r, "methods", ())}

    env = {k: v for k, v in os.environ.items() if k.lower() not in ("no_proxy", "http_proxy")}
    with HTTPServer(("127.0.0.1", 0), _Stub) as server:
        address = f"127.0.0.1:{server.server_port}"
        env["http_proxy"] = f"http://{address}"
        code = probe[3].replace(listener, address)
        worker = threading.Thread(target=server.serve_forever)
        worker.start()

        def run(status):
            server.status, server.seen = status, []
            returncode = subprocess.run([sys.executable, "-c", code], env=env, capture_output=True, timeout=30).returncode
            assert not [p for p in server.seen if p.startswith("http://")]  # nothing went through the proxy
            return returncode

        try:
            assert run(dict.fromkeys(paths, 200)) == 0
            assert server.seen == paths
            for failing in paths:
                assert run({**dict.fromkeys(paths, 200), failing: 503}) != 0, failing
        finally:
            server.shutdown()
            worker.join()
