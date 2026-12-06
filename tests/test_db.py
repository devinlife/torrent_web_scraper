import sqlite3
from datetime import datetime
from unittest.mock import Mock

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


def test_prune_runs_by_start_time(tmp_path, monkeypatch):
    clock = Mock(spec=datetime)
    clock.now.return_value = datetime(2026, 1, 1, 11, 59, 59)
    monkeypatch.setattr(db, "datetime", clock)
    conn = db.connect(tmp_path / "app.db")
    for status in ("ok", "error", "partial"):
        db.finish_run(conn, db.create_run(conn), status, 0, 0, "")
    running = db.create_run(conn)
    own = db.create_run(conn)
    db.finish_run(conn, own, "error", 0, 0, "")  # the caller's own run, already marked finished
    finished_late = db.create_run(conn)
    at_cutoff, after_cutoff = db.create_run(conn), db.create_run(conn)
    for rid, started in ((at_cutoff, "2026-01-01T12:00:00"), (after_cutoff, "2026-01-01T12:00:01")):
        conn.execute("UPDATE runs SET started=?, status='ok' WHERE id=?", (started, rid))
    clock.now.return_value = datetime(2026, 1, 31, 12, 0, 0)
    db.finish_run(conn, finished_late, "ok", 0, 0, "")
    assert db.prune_runs(conn, keep=own) == 4
    assert {r["id"] for r in db.list_runs(conn)} == {running, own, at_cutoff, after_cutoff}
    assert db.prune_runs(conn, 31) == 0
    assert db.prune_runs(conn, 30) == 1
    assert db.prune_runs(conn) == 0
    assert {r["id"] for r in db.list_runs(conn)} == {running, at_cutoff, after_cutoff}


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
    assert last[b]["episode"] == "B1"
