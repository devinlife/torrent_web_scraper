import asyncio
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from app import config, db
from app.browser import FetchResult
from app.scheduler import Scheduler, run_once

FIX = Path(__file__).parent / "fixtures"
HASH = "4e4d86cbee91db107def6d3fd24271afd28130e2"
BOARD = "https://torrentsome268.com/v-4-16"
PAGES = {
    BOARD: "torrentsome/board.html",
    "https://torrentsome268.com/v/311439": "torrentsome/detail.html",
    "https://torrentzota206.com/t/4/16.html": "torrentzota/board.html",
    "https://torrentzota206.com/torrent/r6o77rg.html": "torrentzota/detail.html",
}
DETAILS = {url for url, page in PAGES.items() if page.endswith("/detail.html")}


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


def test_interval_min_5(tmp_path):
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


class EditsProgramsMidCrawl(FakeBrowser):
    """Runs `edit` once, while the crawler awaits the first fetch of one of `urls`."""

    def __init__(self, edit, urls):
        super().__init__()
        self.edit, self.urls_to_edit = edit, urls
        self.fetched_by_edit: list[str] = []  # the urls asked for up to and including the one that ran the edit

    async def fetch(self, url, **kw):
        if url in self.urls_to_edit and self.edit:
            self.edit, edit = None, self.edit
            self.fetched_by_edit = [*self.urls, url]
            edit()
        return await super().fetch(url, **kw)


def _crawl_one_site(tmp_path, edit, during):
    """Crawls one site whose one match is 놀면 뭐하니, running `edit` from another connection (as the web app
    would beside a standalone crawl) while the crawler awaits `during`: the board, the detail page or Transmission;
    or, for "write+k", right before the k-th statement the crawler runs once Transmission has answered."""
    conn = db.connect(tmp_path / "app.db")
    db.update_site(conn, 1, boards=["/v-4-16"])
    for i in (2, 3):
        db.update_site(conn, i, enabled=False)
    noh = next(p["id"] for p in db.list_programs(conn) if p["name"] == "놀면 뭐하니")
    conn.execute("DELETE FROM programs WHERE id > ?", (noh,))  # its id is now the highest, so reusable
    web = db.connect(tmp_path / "app.db")
    edited = []
    run_edit = lambda: edited.append(edit(web, noh))  # noqa: E731
    add = (lambda m: run_edit() or "added") if during == "transmission" else (lambda m: "added")
    browser = FakeBrowser()
    if during in ("board", "detail"):
        browser = EditsProgramsMidCrawl(run_edit, {BOARD} if during == "board" else DETAILS)
    elif during.startswith("write"):
        k, answered, statements = int(during.partition("+")[2] or 0), [], []

        def add(m):
            answered.append(m)
            return "added"

        def trace(_sql):  # runs as a statement starts, before it reads or writes
            if answered and len(statements) <= k:
                statements.append(_sql)
                if len(statements) == k + 1:
                    run_edit()
        conn.set_trace_callback(trace)
    asyncio.run(run_once(conn, browser, add_magnet=add))
    conn.set_trace_callback(None)
    assert edited, "the edit never ran"
    if during == "board":
        assert not DETAILS & set(browser.fetched_by_edit)
    [d] = db.list_downloads(conn)
    assert d["info_hash"] == HASH
    return conn, noh, d


# while a fetch or Transmission is awaited, and on each side of the download's insert
DURING = ["board", "detail", "transmission", "write", "write+1", "write+2"]



@pytest.mark.parametrize("during", DURING)
@pytest.mark.parametrize("new_name", ["다른 프로그램", "놀면 뭐하니"])
def test_download_of_replaced_program_keeps_no_program(tmp_path, monkeypatch, during, new_name):
    from tests.test_views import programs_rows

    def replace(conn, noh):
        db.delete_program(conn, noh)
        assert db.add_program(conn, new_name, ["any"]) == noh

    conn, noh, d = _crawl_one_site(tmp_path, replace, during)
    assert d["program_id"] is None
    assert db.latest_download_per_program(conn) == {}
    assert '<span class="dim">없음</span>' in programs_rows(conn, monkeypatch)[new_name]


@pytest.mark.parametrize("during", DURING)
def test_download_of_deleted_program_keeps_no_program(tmp_path, during):
    conn, noh, d = _crawl_one_site(tmp_path, lambda conn, noh: db.delete_program(conn, noh), during)
    assert d["program_id"] is None


@pytest.mark.parametrize("during", DURING)
def test_download_of_program_edited_mid_crawl_keeps_it(tmp_path, during):
    def edit(conn, noh):
        db.set_program_enabled(conn, noh, False)
        db.set_program_resolution(conn, noh, ["1080p"])
        db.delete_program(conn, next(p["id"] for p in db.list_programs(conn) if p["id"] != noh))

    conn, noh, d = _crawl_one_site(tmp_path, edit, during)
    assert d["program_id"] == noh
