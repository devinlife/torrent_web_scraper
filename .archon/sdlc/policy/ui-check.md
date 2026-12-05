# UI check policy

This project's additions to the SDLC pack's default UI check policy. The reviewer reads
the default first and this file after it.

- The app is the FastAPI web UI in `app/main.py`. In the scratch worktree run
  `uv sync --frozen`. Startup launches Playwright's Chromium for the pinned
  `playwright==1.48.0`; when startup fails because that browser is missing, run
  `uv run playwright install chromium` once and start again.
- `D=$ARTIFACTS_DIR/ui-data` is the app's data dir. A fresh database starts a crawl of
  the live torrent sites as soon as the app boots, so seed one finished run first; the
  next crawl is then one interval (60 minutes) away:
  `DATA_DIR=$D uv run python -c "from app import config, db; c = db.connect(config.DB_PATH); db.finish_run(c, db.create_run(c), 'ok', 0, 0, 'ui-check seed')"`
- Start it on an unused port, on 127.0.0.1 only, with empty credentials, record its PID,
  and open `http://127.0.0.1:<port>/`:
  `APP_ENV=dev DATA_DIR=$D TRANSMISSION_URL= TRANSMISSION_USER= TRANSMISSION_PASSWORD= CLAUDE_CODE_OAUTH_TOKEN= ANTHROPIC_API_KEY= uv run uvicorn app.main:app --host 127.0.0.1 --port <port>`
- `APP_ENV` stays `dev`, where every crawl is a dry run. Never set `APP_ENV=prod`, never
  point `DATA_DIR` at `./data`, and never run `./server.sh`.
- Do not press 지금 실행 or 진단: the first crawls the live torrent sites, the second
  runs a paid Claude agent against them. When a change can only be seen through one of
  them, say so in the review instead of pressing it.
