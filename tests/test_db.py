import sqlite3

import pytest

from app import db

HASH = "4e4d86cbee91db107def6d3fd24271afd28130e2"


def test_seed_and_rules(tmp_path):
    path = tmp_path / "app.db"
    db.connect(path).close()
    conn = db.connect(path)
    assert len(db.list_programs(conn)) == 17 and len(db.list_sites(conn)) == 5
    assert {p["name"] for p in db.list_programs(conn, enabled_only=True)} == {"놀면 뭐하니", "라디오스타"}
    assert len(db.list_sites(conn, enabled_only=True)) == 3
    assert db.get_setting(conn, "interval_min") == "60" and db.get_setting(conn, "doctor_model") == "sonnet"
    assert db.get_site(conn, 1)["boards"] == ["/v-4-16", "/v-2-13", "/v-4-17"]

    p = db.list_programs(conn, enabled_only=True)[0]["id"]
    assert db.add_download(conn, HASH, p, "E348.261017", "t", "s")
    assert not db.add_download(conn, HASH, p, "E999", "t", "s")
    assert not db.add_download(conn, "0" * 40, p, "E348.261017", "t", "s")
    assert db.episode_exists(conn, p, "E348.261017") and db.download_exists(conn, HASH)
    assert db.add_download(conn, "1" * 40, p, None, "t", "s")
    assert db.add_download(conn, "2" * 40, p, None, "t", "s")
    assert db.list_downloads(conn)[0]["program_name"]


def test_every_program_is_crawled_with_its_registration(tmp_path):
    path = tmp_path / "app.db"
    conn = db.connect(path)
    tokens = conn.execute("DELETE FROM settings WHERE key LIKE ? || '%'", (db.REGISTRATION,))
    assert tokens.rowcount == 17  # now a DB from before registrations
    conn = db.connect(path)
    assert [p["name"] for p in db.programs_to_crawl(conn)] == ["라디오스타", "놀면 뭐하니"]
    db.set_program_enabled(conn, 2, True)
    assert "돌싱포맨" in [p["name"] for p in db.programs_to_crawl(conn)]

    snapshot = db.programs_to_crawl(conn)
    db.connect(path).close()  # another process opens the same DB
    assert db.programs_to_crawl(conn) == snapshot
    db.add_download(conn, HASH, 2, "E1", "t", "s", next(p["registration"] for p in snapshot if p["id"] == 2))
    assert db.list_downloads(conn)[0]["program_id"] == 2

    last = db.list_programs(conn)[-1]["id"]
    conn.execute("DELETE FROM programs WHERE id=?", (last,))  # outside the app: its token stays
    assert db.add_program(conn, "새 프로그램", ["any"]) == last
    tokens = {p["name"]: p["registration"] for p in db.programs_to_crawl(conn)}
    assert len(set(tokens.values())) == 4 and "새 프로그램" in tokens


def test_startup_shows_no_program_the_crawl_skips(tmp_path, monkeypatch):
    """Another connection, at every statement of a startup that seeds the programs, sees each enabled program
    together with its registration."""
    path = tmp_path / "app.db"
    conn = db.connect(path)
    for p in db.list_programs(conn):
        db.delete_program(conn, p["id"])
    conn.close()
    peer = sqlite3.connect(path, isolation_level=None)
    peer.row_factory = sqlite3.Row
    views = []

    def look(_sql=None):
        views.append(([p["name"] for p in db.list_programs(peer, enabled_only=True)],
                      [p["name"] for p in db.programs_to_crawl(peer)]))

    connect = sqlite3.connect

    def traced(*a, **kw):
        c = connect(*a, **kw)
        c.set_trace_callback(look)
        return c

    monkeypatch.setattr(sqlite3, "connect", traced)
    db.connect(path)
    look()
    assert all(enabled == crawled for enabled, crawled in views), views
    assert views[-1][1] == ["라디오스타", "놀면 뭐하니"]


def test_failed_program_edit_changes_nothing(tmp_path):
    conn = db.connect(tmp_path / "app.db")

    def deny(action, table):  # fails one of the two writes of a registration or a removal
        conn.set_authorizer(lambda a, t, *_: sqlite3.SQLITE_DENY if (a, t) == (action, table) else sqlite3.SQLITE_OK)

    deny(sqlite3.SQLITE_INSERT, "settings")
    with pytest.raises(sqlite3.DatabaseError):
        db.add_program(conn, "새 프로그램", ["any"])
    conn.set_authorizer(None)
    assert "새 프로그램" not in [p["name"] for p in db.list_programs(conn)]
    pid = db.add_program(conn, "새 프로그램", ["any"])
    [snapshot] = [p for p in db.programs_to_crawl(conn) if p["id"] == pid]

    deny(sqlite3.SQLITE_DELETE, "programs")
    with pytest.raises(sqlite3.DatabaseError):
        db.delete_program(conn, pid)
    conn.set_authorizer(None)
    assert snapshot in db.programs_to_crawl(conn)
    db.add_download(conn, HASH, pid, "E1", "t", "s", snapshot["registration"])
    assert db.list_downloads(conn)[0]["program_id"] == pid


def test_program_validation(tmp_path):
    conn = db.connect(tmp_path / "app.db")
    for name, res in [("", []), ("x", ["480p"]), ("라디오스타", [])]:
        with pytest.raises(ValueError):
            db.add_program(conn, name, res)
    pid = db.add_program(conn, "x", ["1080p", "720p"])
    assert db.list_programs(conn)[-1]["resolution"] == "720p,1080p"
    db.set_program_resolution(conn, pid, [])
    assert db.list_programs(conn)[-1]["resolution"] == "any"
    with pytest.raises(ValueError):
        db.set_program_resolution(conn, pid, ["480p"])


def test_clean_resolution():
    assert db.clean_resolution([]) == "any"
    assert db.clean_resolution(["any"]) == "any"
    assert db.clean_resolution(["", " "]) == "any"
    assert db.clean_resolution(["1080p", "720p", "720p"]) == "720p,1080p"
    with pytest.raises(ValueError):
        db.clean_resolution(["480p"])


def test_migrate_old_programs_check(tmp_path):
    path = tmp_path / "app.db"
    old = sqlite3.connect(path)
    old.executescript(db.DDL.replace("CHECK (resolution <> '')", "CHECK (resolution IN ('720p','1080p','any'))"))
    old.execute("INSERT INTO programs(id, name, resolution) VALUES (7, '놀면', '720p')")
    old.execute("INSERT INTO downloads VALUES (?, 7, 'E1', 't', 's', '2026-10-18T00:00:00')", (HASH,))
    old.commit()
    old.close()
    conn = db.connect(path)
    db.set_program_resolution(conn, 7, ["720p", "1080p"])
    assert db.list_programs(conn)[0]["resolution"] == "720p,1080p"
    assert db.list_downloads(conn)[0]["program_id"] == 7
    conn.close()
    db.connect(path).close()  # second connect: no rebuild


def test_migrate_adds_site_pages(tmp_path):
    path = tmp_path / "app.db"
    old = sqlite3.connect(path)
    old.executescript(db.DDL.replace(",\n  " + db.PAGES_COL, ""))
    old.execute("INSERT INTO sites(name, url) VALUES ('a', 'https://a.com')")
    old.commit()
    old.close()
    conn = db.connect(path)
    assert db.get_site(conn, 1)["pages"] == 3
    db.update_site(conn, 1, pages=5)
    assert db.get_site(conn, 1)["pages"] == 5
    with pytest.raises(sqlite3.IntegrityError):
        db.update_site(conn, 1, pages=11)


def test_stale_marking_and_progress(tmp_path):
    path = tmp_path / "app.db"
    conn = db.connect(path)
    rid = db.create_run(conn)
    did = db.create_doctor_report(conn, 1, "sonnet")
    db.append_doctor_progress(conn, did, "one")
    db.append_doctor_progress(conn, did, "two")
    assert db.get_doctor_report(conn, did)["progress"].splitlines() == ["one", "two"]
    conn.close()
    conn = db.connect(path)
    assert db.get_run(conn, rid)["status"] == "error"
    assert db.get_doctor_report(conn, did)["status"] == "error"
    assert db.latest_doctor_report_per_site(conn)[1]["id"] == did


def test_clean_site_fields():
    assert db.clean_site_fields(" https://x.com/ ", ["/a", "", " /b "]) == ("https://x.com", ["/a", "/b"])
    for url, boards in [("https://x.com?", ["/a"]), ("https://x.com", []), ("https://x.com", ["", " "]),
                        ("https://x.com", ["/a\n/b"]), ("https://x.com", ["a"]), ("ftp://x.com", ["/a"])]:
        with pytest.raises(ValueError):
            db.clean_site_fields(url, boards)


def test_prune_downloads(tmp_path):
    from datetime import datetime, timedelta
    conn = db.connect(tmp_path / "app.db")
    pid = db.add_program(conn, "x", ["any"])
    for h, days in (("old", 31), ("new", 29)):
        db.add_download(conn, h, pid, h, h, "s")
        conn.execute("UPDATE downloads SET added_at=? WHERE info_hash=?",
                     ((datetime.now() - timedelta(days=days)).isoformat(timespec="seconds"), h))
    assert db.prune_downloads(conn) == 1
    assert [d["info_hash"] for d in db.list_downloads(conn)] == ["new"]


def test_url_changes(tmp_path):
    conn = db.connect(tmp_path / "app.db")
    db.add_url_change(conn, 1, "https://a1.com", "https://a2.com", "domain_probe")
    db.add_url_change(conn, 1, "https://a2.com", "https://a3.com", "redirect")
    db.add_url_change(conn, 2, "https://b1.com", "https://b2.com", "redirect")
    assert [c["new_url"] for c in db.list_url_changes(conn, 1)] == ["https://a3.com", "https://a2.com"]
    assert len(db.list_url_changes(conn)) == 3 and len(db.list_url_changes(conn, limit=1)) == 1
    conn.execute("DELETE FROM sites WHERE id=1")
    assert [c["site_id"] for c in db.list_url_changes(conn)] == [2]


def test_url_changes_per_site_cap(tmp_path):
    conn = db.connect(tmp_path / "app.db")
    for n in range(7):  # site 1 is old and noisy, site 2 is newer
        db.add_url_change(conn, 1, f"https://a{n}.com", f"https://a{n + 1}.com", "redirect")
    db.add_url_change(conn, 2, "https://b1.com", "https://b2.com", "redirect")
    rows = db.list_url_changes(conn, limit=-1, per_site=5)
    s1 = [r for r in rows if r["site_id"] == 1]
    assert len(s1) == 5 and s1[0]["new_url"] == "https://a7.com" and {r["total"] for r in s1} == {7}
    assert [r["site_id"] for r in rows if r["site_id"] == 2] == [2]


def test_latest_download_per_program(tmp_path):
    conn = db.connect(tmp_path / "app.db")
    a, b, c = (db.add_program(conn, n, ["any"]) for n in ("a", "b", "c"))
    for h, pid, at in (("a1", a, "2026-10-18T19:23:00"), ("a2", a, "2026-10-19T08:00:00"),
                       ("a0", a, "2026-10-01T00:00:00"), ("b1", b, "2026-10-02T00:00:00")):
        db.add_download(conn, h, pid, h.upper(), h, "s-" + h)
        conn.execute("UPDATE downloads SET added_at=? WHERE info_hash=?", (at, h))
    db.add_download(conn, "orphan", c, "E9", "orphan", "s")
    db.delete_program(conn, c)  # program_id becomes NULL
    last = db.latest_download_per_program(conn)
    assert set(last) == {a, b}
    assert (last[a]["episode"], last[a]["site"], last[a]["added_at"]) == ("A2", "s-a2", "2026-10-19T08:00:00")
    assert last[b]["info_hash"] == "b1"
