import asyncio
import inspect
import sqlite3
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import create_autospec

import pytest

from app import config, db
from app.browser import FetchResult
from app.scheduler import Scheduler, run_once

FIX = Path(__file__).parent / "fixtures"
HASH = "4e4d86cbee91db107def6d3fd24271afd28130e2"
PAGES = {
    "https://torrentsome268.com/v-4-16": "torrentsome/board.html",
    "https://torrentsome268.com/v/311439": "torrentsome/detail.html",
    "https://torrentzota206.com/t/4/16.html": "torrentzota/board.html",
    "https://torrentzota206.com/torrent/r6o77rg.html": "torrentzota/detail.html",
}
DETAILS = {"https://torrentsome268.com/v/311439", "https://torrentzota206.com/torrent/r6o77rg.html"}


DOWN = FetchResult(0, "", "", "net::ERR_CONNECTION_CLOSED")


class FakeBrowser:
    def __init__(self, script: dict[str, list] | None = None):
        self.urls: list[str] = []
        self.script = script or {}  # url -> results returned in order, the last one repeating

    async def fetch(self, url, **kw):
        self.urls.append(url)
        if seq := self.script.get(url):
            r = seq.pop(0) if len(seq) > 1 else seq[0]
            return FetchResult(200, url, (FIX / r).read_text(encoding="utf-8"), None) if isinstance(r, str) else r
        if url in PAGES:
            return FetchResult(200, url, (FIX / PAGES[url]).read_text(encoding="utf-8"), None)
        return FetchResult(0, url, "", "net::ERR_NAME_NOT_RESOLVED")


def test_run_once_adds_once(tmp_path):
    conn = db.connect(tmp_path / "app.db")
    db.update_site(conn, 1, boards=["/v-4-16"])
    db.update_site(conn, 2, boards=["/t/4/16.html"])
    db.update_site(conn, 3, enabled=False)
    calls: list[str] = []
    add = lambda m: calls.append(m) or "added"  # noqa: E731

    b = FakeBrowser()
    run = db.get_run(conn, asyncio.run(run_once(conn, b, add_magnet=add)))
    assert (run["status"], run["added"]) == ("ok", 1), run["log"]
    assert calls == [f"magnet:?xt=urn:btih:{HASH}"]
    assert "skip: episode exists" in run["log"]  # zota's copy never hits the detail page
    assert "https://torrentzota206.com/torrent/r6o77rg.html" not in b.urls

    b = FakeBrowser()
    run = db.get_run(conn, asyncio.run(run_once(conn, b, add_magnet=add)))
    assert run["added"] == 0 and len(calls) == 1
    assert not DETAILS & set(b.urls)


def _moved_site(tmp_path):
    conn = db.connect(tmp_path / "app.db")
    db.update_site(conn, 1, url="https://torrentsome266.com", boards=["/v-4-16"])  # 268 is the +2 candidate
    for i in (2, 3):
        db.update_site(conn, i, enabled=False)
    return conn


def test_domain_probe_moves_site(tmp_path):
    conn = _moved_site(tmp_path)
    run = db.get_run(conn, asyncio.run(run_once(conn, FakeBrowser(), add_magnet=lambda m: "added")))
    assert "domain moved https://torrentsome266.com -> https://torrentsome268.com" in run["log"]
    assert run["added"] == 1 and run["status"] == "ok", run["log"]
    assert db.get_site(conn, 1)["url"] == "https://torrentsome268.com"
    [c] = db.list_url_changes(conn)
    assert (c["site_id"], c["old_url"], c["new_url"], c["reason"]) == (
        1, "https://torrentsome266.com", "https://torrentsome268.com", "domain_probe")


def test_redirect_records_change(tmp_path):
    conn = _moved_site(tmp_path)
    old = "https://torrentsome266.com/v-4-16"
    b = FakeBrowser({old: [FetchResult(200, "https://torrentsome268.com/v-4-16",
                                       (FIX / "torrentsome/board.html").read_text(encoding="utf-8"), None)]})
    asyncio.run(run_once(conn, b, add_magnet=lambda m: "added"))
    [c] = db.list_url_changes(conn)
    assert (c["new_url"], c["reason"]) == ("https://torrentsome268.com", "redirect")


def test_domain_probe_dry_run_changes_nothing(tmp_path):
    conn = _moved_site(tmp_path)
    run = db.get_run(conn, asyncio.run(run_once(conn, FakeBrowser(), dry_run=True)))
    assert "would move https://torrentsome266.com -> https://torrentsome268.com (dry-run)" in run["log"]
    assert "dry-run: would add " + HASH in run["log"] and run["status"] == "ok"
    assert db.get_site(conn, 1)["url"] == "https://torrentsome266.com"
    assert not db.get_site(conn, 1)["last_ok_at"]
    assert db.list_url_changes(conn) == []


def test_domain_probe_original_recovers(tmp_path):
    conn = _moved_site(tmp_path)
    b = FakeBrowser({"https://torrentsome266.com/v-4-16": [DOWN, "torrentsome/board.html"]})
    run = db.get_run(conn, asyncio.run(run_once(conn, b, add_magnet=lambda m: "added")))
    assert "/v-4-16 recovered, not moving" in run["log"], run["log"]
    assert "domain moved" not in run["log"]
    assert db.get_site(conn, 1)["url"] == "https://torrentsome266.com"
    assert db.list_url_changes(conn) == []


def test_transmission_unconfigured_is_partial(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "TRANSMISSION_URL", "")  # real add_magnet: Request("") raises ValueError
    conn = db.connect(tmp_path / "app.db")
    db.update_site(conn, 1, boards=["/v-4-16"])
    for i in (2, 3):
        db.update_site(conn, i, enabled=False)
    run = db.get_run(conn, asyncio.run(run_once(conn, FakeBrowser())))
    assert run["status"] == "partial" and "transmission FAIL" in run["log"], run["log"]
    assert db.list_downloads(conn) == []


def test_failed_later_board_is_partial(tmp_path):
    conn = db.connect(tmp_path / "app.db")
    db.update_site(conn, 1, boards=["/v-4-16", "/v-2-13"])  # the fake browser only knows /v-4-16
    for i in (2, 3):
        db.update_site(conn, i, enabled=False)
    run = db.get_run(conn, asyncio.run(run_once(conn, FakeBrowser(), add_magnet=lambda m: "added")))
    assert run["status"] == "partial", run["log"]
    assert db.get_site(conn, 1)["last_ok_at"]


def test_interval_min_5(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "DRY_RUN", False)
    conn = db.connect(tmp_path / "app.db")
    s = Scheduler(conn, None)
    with pytest.raises(ValueError):
        s.set_interval(4)
    s.set_interval(5)
    assert db.get_setting(conn, "interval_min") == "5"

    db.set_setting(conn, "interval_min", "1")  # legacy value is read as 5
    rid = db.create_run(conn)

    async def go():
        s.start()
        await asyncio.sleep(0.05)
        await s.stop()
    asyncio.run(go())
    started = datetime.fromisoformat(db.get_run(conn, rid)["started"])
    assert s.next_run_at == started + timedelta(minutes=5)


def test_older_board_pages_are_crawled(tmp_path):
    conn = db.connect(tmp_path / "app.db")
    db.update_site(conn, 1, boards=["/v-4-16"])
    for i in (2, 3):
        db.update_site(conn, i, enabled=False)
    # the matching post has slid to page 2; page 1 shows other posts
    page1 = FetchResult(200, "https://torrentsome268.com/v-4-16", '<a href="/v/1">other show</a>', None)
    b = FakeBrowser({"https://torrentsome268.com/v-4-16": [page1],
                     "https://torrentsome268.com/v-4-16?page=2": ["torrentsome/board.html"]})
    run = db.get_run(conn, asyncio.run(run_once(conn, b, add_magnet=lambda m: "added")))
    assert run["added"] == 1 and run["status"] == "ok", run["log"]
    assert "https://torrentsome268.com/v-4-16?page=3" in b.urls and "page 3 FAIL" in run["log"]

    db.update_site(conn, 1, pages=1)  # this site set to page 1 only
    b = FakeBrowser()
    asyncio.run(run_once(conn, b, dry_run=True))
    assert not [u for u in b.urls if "?page=" in u]


@pytest.mark.parametrize("dry_run", [False, True])
def test_run_once_prunes_old_runs_unless_dry_run(tmp_path, monkeypatch, dry_run):
    real, kept = db.prune_runs, []

    def spy(*args, **kwargs):
        kept.append(inspect.signature(real).bind(*args, **kwargs).arguments.get("keep"))
        return real(*args, **kwargs)
    monkeypatch.setattr(db, "prune_runs", spy)
    conn = db.connect(tmp_path / "app.db")
    month_ago = db._stamp(datetime.now() - timedelta(days=31))
    old = [db.create_run(conn) for _ in range(2)]
    conn.execute("UPDATE runs SET started=?, status='ok'", (month_ago,))
    recent = db.create_run(conn)
    conn.execute("UPDATE runs SET started=?, status='ok' WHERE id=?",
                 (db._stamp(datetime.now() - timedelta(days=15)), recent))
    rid = asyncio.run(run_once(conn, FakeBrowser(), dry_run=dry_run, add_magnet=lambda m: "added"))
    run = db.get_run(conn, rid)
    assert run is not None and "done:" in run["log"]
    assert all((db.get_run(conn, i) is None) is not dry_run for i in old)
    assert db.get_run(conn, recent) is not None
    assert ("pruned 2 runs older than 30 days" in run["log"]) is not dry_run
    assert kept == ([] if dry_run else [rid])


def test_run_once_finishes_when_prune_fails(tmp_path, monkeypatch):
    monkeypatch.setattr(db, "prune_runs", create_autospec(
        db.prune_runs, side_effect=sqlite3.OperationalError("disk I/O error injected")))
    conn = db.connect(tmp_path / "app.db")
    db.update_site(conn, 1, boards=["/v-4-16"])
    db.update_site(conn, 2, enabled=False)
    db.update_site(conn, 3, enabled=False)
    run = db.get_run(conn, asyncio.run(run_once(conn, FakeBrowser(), add_magnet=lambda m: "added")))
    assert (run["status"], run["added"]) == ("ok", 1)
    assert "disk I/O error injected" in run["log"]


def test_run_once_finishes_when_sqlite_rejects_runs_prune(tmp_path):
    conn = db.connect(tmp_path / "app.db")
    db.update_site(conn, 1, boards=["/v-4-16"])
    db.update_site(conn, 2, enabled=False)
    db.update_site(conn, 3, enabled=False)
    old = db.create_run(conn)
    conn.execute("UPDATE runs SET started=?, status='ok' WHERE id=?",
                 (db._stamp(datetime.now() - timedelta(days=31)), old))
    conn.execute("CREATE TEMP TRIGGER fail_prune BEFORE DELETE ON runs "
                 "BEGIN SELECT RAISE(ABORT, 'disk I/O error injected'); END")
    run = db.get_run(conn, asyncio.run(run_once(conn, FakeBrowser(), add_magnet=lambda m: "added")))
    assert (run["status"], run["added"]) == ("ok", 1)
    assert "disk I/O error injected" in run["log"]
    assert "pruned 0 runs" not in run["log"]
    assert db.get_run(conn, old) is not None


def test_dry_run_scheduler_waits_for_trigger(monkeypatch):
    calls = []

    async def fake_run(conn, browser, *, dry_run):
        calls.append(dry_run)

    monkeypatch.setattr("app.scheduler.run_once", fake_run)

    async def check():
        scheduler = Scheduler(None, None)
        scheduler.start()
        try:
            await asyncio.sleep(0)
            assert not calls and scheduler.next_run_at is None
            assert scheduler.trigger_now()
            await asyncio.sleep(0)
            assert calls == [True]
        finally:
            await scheduler.stop()

    asyncio.run(check())
