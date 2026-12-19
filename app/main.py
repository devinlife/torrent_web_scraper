"""FastAPI app: lifespan wiring and the plain-HTML screens."""
import asyncio
import logging
import sqlite3
from contextlib import asynccontextmanager
from datetime import datetime, timedelta

from http import HTTPStatus
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, Form, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
from starlette.exceptions import HTTPException as StarletteHTTPException

from app import config, db, doctor
from app.browser import Browser
from app.scheduler import Scheduler
from app.views import go, templates

logging.basicConfig(level=logging.INFO)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logging.info("APP_ENV=%s dry_run=%s db=%s", config.APP_ENV, config.DRY_RUN, config.DB_PATH)
    conn = db.connect(config.DB_PATH)
    browser = Browser()
    await browser.start()
    sched = Scheduler(conn, browser)
    sched.start()
    app.state.db, app.state.browser, app.state.scheduler = conn, browser, sched
    yield
    for t in list(doctor._tasks):
        t.cancel()
    await asyncio.gather(*doctor._tasks, return_exceptions=True)
    await sched.stop()
    await browser.stop()
    conn.close()


app = FastAPI(lifespan=lifespan)
app.include_router(doctor.router)
app.mount("/static", StaticFiles(directory=Path(__file__).parent / "static"), name="static")


def page(request: Request, name: str, status_code: int = 200, **ctx):
    return templates.TemplateResponse(request, name, ctx, status_code=status_code)


@app.exception_handler(StarletteHTTPException)
async def http_error(request: Request, exc: StarletteHTTPException):
    default = exc.detail == HTTPStatus(exc.status_code).phrase  # Starlette's English default, e.g. "Not Found"
    msg = ("페이지를 찾을 수 없습니다." if exc.status_code == 404 else "요청을 처리할 수 없습니다.") if default else exc.detail
    return page(request, "error.html", exc.status_code, code=exc.status_code, message=msg)


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError):
    return page(request, "error.html", 422, code=422, message="입력값이 올바르지 않습니다.")


def stale_before(conn) -> str:
    """A site with no success since this time (3 intervals ago) is flagged."""
    stale = datetime.now() - timedelta(minutes=3 * int(db.get_setting(conn, "interval_min", "60")))
    return stale.isoformat(timespec="seconds")


def stale_sites(conn, sites) -> list:
    """Enabled sites with no success since stale_before(); none in a dry run, which never records success."""
    cut = stale_before(conn)
    return [] if config.DRY_RUN else [s for s in sites if (s["last_ok_at"] or "") < cut]


def shell(request: Request) -> dict:
    """Menu count, footer status line and clock for base.html; {} before startup (templates cope without it)."""
    conn = getattr(request.app.state, "db", None)
    if conn is None:
        return {}
    sched = request.app.state.scheduler
    return {"shell": {"stale": len(stale_sites(conn, db.list_sites(conn, enabled_only=True))),
                      "running": sched.running, "next_run_at": sched.next_run_at, "now": datetime.now()}}


templates.context_processors.append(shell)


class LastRun(BaseModel):
    id: int
    status: str
    started: str


class Health(BaseModel):
    ok: Literal[True]
    env: str
    db: Literal["ok"]
    version: str = config.RELEASE_TAG
    revision: str = config.RELEASE_SHA
    last_run: LastRun | None


class Unhealthy(BaseModel):
    ok: Literal[False]
    env: str
    db: Literal["error"]


DB_UNAVAILABLE = HTTPStatus.SERVICE_UNAVAILABLE


@app.get("/healthz", response_model=Health, responses={DB_UNAVAILABLE: {"model": Unhealthy}})
async def healthz(request: Request):
    """Liveness for the compose healthcheck: one light DB query. A failed last run is still healthy."""
    try:
        last_run = db.latest_run(request.app.state.db)
    except sqlite3.Error:
        return JSONResponse(Unhealthy(ok=False, env=config.APP_ENV, db="error").model_dump(),
                            status_code=DB_UNAVAILABLE)
    return {"ok": True, "env": config.APP_ENV, "db": "ok", "last_run": last_run}


# dashboard
@app.get("/")
async def index(request: Request, msg: str | None = None):
    conn, sched = request.app.state.db, request.app.state.scheduler
    nxt, now = sched.next_run_at, datetime.now()
    sites = db.list_sites(conn, enabled_only=True)
    stale = stale_sites(conn, sites)
    return page(request, "index.html", next_run_at=nxt, running=sched.running or msg == "started",
                due=bool(nxt and nxt <= now), interval_min=db.get_setting(conn, "interval_min", "60"), msg=msg,
                runs=db.list_runs(conn, 10), downloads=db.list_downloads(conn, 20),
                day_ago=(now - timedelta(days=1)).isoformat(timespec="seconds"),
                sites=sites, stale_sites=stale, programs=db.list_programs(conn))


@app.post("/run-now")
async def run_now(request: Request):
    ok = request.app.state.scheduler.trigger_now()
    return RedirectResponse("/?msg=started" if ok else "/?msg=already-running", status_code=303)


@app.post("/settings/interval")
async def set_interval(request: Request, minutes: int = Form(ge=5, le=1440)):
    request.app.state.scheduler.set_interval(minutes)
    return go("/", msg="interval")


@app.post("/settings/doctor-model")
async def set_doctor_model(request: Request, model: str = Form()):
    if model not in db.MODELS:
        raise HTTPException(400, "모델은 sonnet 또는 opus만 됩니다.")
    db.set_setting(request.app.state.db, "doctor_model", model)
    return go("/sites", msg="model")


@app.get("/runs/{id}")
async def run_detail(request: Request, id: int):
    run = db.get_run(request.app.state.db, id)
    if not run:
        raise HTTPException(404, "실행 기록이 없습니다.")
    return page(request, "run.html", run=run)


# programs
@app.get("/programs")
async def programs(request: Request, error: str | None = None, msg: str | None = None):
    conn = request.app.state.db
    return page(request, "programs.html", programs=db.list_programs(conn),
                last=db.latest_download_per_program(conn), error=error, msg=msg)


@app.post("/programs")
async def add_program(request: Request, name: str = Form(), resolution: list[str] = Form([])):
    try:
        db.add_program(request.app.state.db, name, resolution)
    except ValueError as e:
        return go("/programs", str(e))
    return go("/programs", msg="added")


@app.post("/programs/{id}/resolution")
async def program_resolution(request: Request, id: int, resolution: list[str] = Form([])):
    try:
        db.set_program_resolution(request.app.state.db, id, resolution)
    except ValueError as e:
        return go("/programs", str(e))
    return go("/programs", msg="resolution")


@app.post("/programs/{id}/enabled")
async def program_enabled(request: Request, id: int, enabled: str = Form()):
    db.set_program_enabled(request.app.state.db, id, enabled == "1")
    return go("/programs")


@app.post("/programs/{id}/delete")
async def program_delete(request: Request, id: int):
    db.delete_program(request.app.state.db, id)
    return go("/programs")


# sites
@app.get("/sites")
async def sites(request: Request, error: str | None = None, msg: str | None = None):
    conn = request.app.state.db
    changes: dict[int, list[dict]] = {}
    for c in db.list_url_changes(conn, limit=-1, per_site=5):
        changes.setdefault(c["site_id"], []).append(c)
    recent = (datetime.now() - timedelta(days=7)).isoformat(timespec="seconds")
    return page(request, "sites.html", sites=db.list_sites(conn), changes=changes, recent=recent, reports=db.latest_doctor_report_per_site(conn),
                stale_before=stale_before(conn), interval_min=db.get_setting(conn, "interval_min", "60"),
                doctor_model=db.get_setting(conn, "doctor_model", "sonnet"), error=error, msg=msg)


@app.post("/sites/{id}/enabled")
async def site_enabled(request: Request, id: int, enabled: str = Form()):
    db.update_site(request.app.state.db, id, enabled=enabled == "1")
    return go("/sites")


@app.post("/sites/{id}")
async def site_edit(request: Request, id: int, url: str = Form(), boards: str = Form(""), pages: int = Form(3)):
    try:
        url, lines = db.clean_site_fields(url, boards.splitlines())
        if not 1 <= pages <= 10:
            raise ValueError("읽을 페이지 수는 1~10입니다")
    except ValueError as e:
        return go("/sites", str(e))
    db.update_site(request.app.state.db, id, url=url, boards=lines, pages=pages)
    return go("/sites", msg="applied")
