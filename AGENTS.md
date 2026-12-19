# AGENTS.md

A personal crawler: it finds new episodes of registered TV programs on Korean torrent
boards and adds their magnets to Transmission on a Raspberry Pi, and a Claude agent
("Doctor") diagnoses a site that stopped working. FastAPI + Jinja web UI, an asyncio
scheduler, Playwright Chromium, SQLite; Python 3.12 with uv. [README.md](README.md)
(Korean) describes the architecture, the local/prod/preview environments, the crawl
rules and the data.

## Commands

- Setup: `uv sync --frozen`
- Full suite: `uv run pytest -q`. Offline, on fixtures under `tests/fixtures`; needs no
  browser, network or `.env`, and takes seconds.
- One test: `uv run pytest tests/test_x.py::test_name -q`

## Start the web UI for a manual check

Startup launches Playwright's Chromium (for the pinned `playwright==1.48.0`; run
`uv run playwright install chromium` when it is missing) and the scheduler. In local and preview the
scheduler waits for a manual trigger. Manual crawls still fetch live sites. Use temporary
data and empty credentials:

```sh
D=$(mktemp -d)
APP_ENV=local DATA_DIR=$D TRANSMISSION_URL= TRANSMISSION_USER= TRANSMISSION_PASSWORD= \
  CLAUDE_CODE_OAUTH_TOKEN= ANTHROPIC_API_KEY= \
  uv run uvicorn app.main:app --host 127.0.0.1 --port 8765
```

Open `http://127.0.0.1:8765/` and stop the server by its PID. Do not press 지금 실행 (it
crawls the live sites) or 진단 (paid, available only in configured prod).

For a change to `Dockerfile`, `compose*.yaml`, `.dockerignore` or `server.sh`, check it in
a fresh temporary worktree without secrets for preview: `./server.sh preview up`, `url`, then
`down` from the same worktree (README, "preview 환경"). The first build takes ~20 minutes.

## Invariants

- Never run `./server.sh prod …` or `./server.sh local dry-run` or `./server.sh preview dry-run` and never set `APP_ENV=prod`: prod adds torrents to the
  real Transmission.
- Never read, write or delete `./data`: it holds the prod and local databases. Point
  `DATA_DIR` at a temporary directory.
- Tests never reach the live torrent sites, the Pi's Transmission or Claude. Use the
  fixtures and monkeypatch the boundary, as `tests/test_scheduler.py` does.
- Never use real `.env`, `.env.local` or `.env.prod` credentials. No secrets in commits. `.env.example` holds empty values only.
- UI text is Korean. New screens, messages and buttons follow the existing wording.
- Commit messages follow the log: `type(scope): 한국어 요약`, such as
  `fix(web): …`, `feat(app): …`, `docs: …`.
