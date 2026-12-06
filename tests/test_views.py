from datetime import datetime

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


def programs_rows(conn, monkeypatch) -> dict[str, str]:
    """GET /programs rendered at NOW, as program name -> its table row."""
    import asyncio
    from types import SimpleNamespace
    from unittest import mock

    from app.main import programs

    monkeypatch.setitem(templates.env.filters, "dt", lambda v: dt(v, NOW))
    monkeypatch.setitem(templates.env.filters, "ago", lambda v: ago(v, NOW))
    req = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(db=conn)))
    with mock.patch("app.main.page", lambda req, tpl, **ctx: ctx):
        ctx = asyncio.run(programs(req))
    html = templates.get_template("programs.html").render(request=SimpleNamespace(url=SimpleNamespace(path="/programs")), **ctx)
    return {p["name"]: next(r for r in html.split("<tr")[1:] if f">{p['name']}</td>" in r) for p in ctx["programs"]}


def _download(conn, h, pid, ep, at, site="s"):
    from app import db

    db.add_download(conn, h, pid, ep, h, site)
    conn.execute("UPDATE downloads SET added_at=? WHERE info_hash=?", (at, h))


def test_programs_page_last_download(tmp_path, monkeypatch):
    from app import db

    conn = db.connect(tmp_path / "app.db")
    got, none = db.add_program(conn, "받은 것", ["any"]), db.add_program(conn, "못 받은 것", ["any"])
    _download(conn, "h1", got, "E12", "2026-10-18T19:18:00", "토렌트썸")
    row = programs_rows(conn, monkeypatch)
    assert "E12 · 토렌트썸 · " in row["받은 것"] and ">10-18 19:18</time>" in row["받은 것"]
    assert "42분 전" in row["받은 것"] and "없음" not in row["받은 것"]
    assert '<span class="dim">없음</span>' in row["못 받은 것"]


def test_programs_page_newest_download_without_episode(tmp_path, monkeypatch):
    from app import db

    conn = db.connect(tmp_path / "app.db")
    p = db.add_program(conn, "회차 없음", ["any"])
    _download(conn, "old", p, "E1", "2026-10-17T10:00:00")
    _download(conn, "new", p, None, "2026-10-18T19:00:00", "토렌트썸")
    row = programs_rows(conn, monkeypatch)["회차 없음"]
    assert "- · 토렌트썸 · " in row and ">10-18 19:00</time>" in row and "1시간 전" in row
    assert "E1" not in row


def test_programs_page_busy_program_hides_no_other(tmp_path, monkeypatch):
    from app import db

    conn = db.connect(tmp_path / "app.db")
    busy, rare = db.add_program(conn, "많이 받음", ["any"]), db.add_program(conn, "가끔 받음", ["any"])
    _download(conn, "rare", rare, "E7", "2026-10-08T12:00:00")
    for i in range(60):
        _download(conn, f"b{i}", busy, f"E{i}", f"2026-10-18T10:{i:02}:00")
    row = programs_rows(conn, monkeypatch)
    assert "E7 · s · " in row["가끔 받음"] and "10일 전" in row["가끔 받음"]
    assert "E59 · s · " in row["많이 받음"]


def test_programs_page_reads_downloads_once(tmp_path, monkeypatch):
    from app import db

    def download_reads(n: int) -> int:
        conn = db.connect(tmp_path / f"{n}.db")
        for i in range(n):
            _download(conn, f"h{i}", db.add_program(conn, f"p{i}", ["any"]), "E1", "2026-10-18T19:00:00")
        reads = []
        conn.set_trace_callback(lambda sql: reads.append(sql) if "downloads" in sql.lower() else None)
        programs_rows(conn, monkeypatch)
        return len(reads)

    assert download_reads(1) == download_reads(6)
