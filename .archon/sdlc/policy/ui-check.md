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
  point `DATA_DIR` at `./data`, and never run `./server.sh` (only `preview`, see Container changes).
- Do not press 지금 실행 or 진단: the first crawls the live torrent sites, the second
  runs a paid Claude agent against them. When a change can only be seen through one of
  them, say so in the review instead of pressing it.

## Container changes

Use the per-worktree preview environment, not uvicorn, when the change touches
`Dockerfile`, `compose*.yaml`, `.dockerignore` or `server.sh`. App and template-only
changes keep the uvicorn route above as the default.

- In your own scratch worktree run `./server.sh preview up`. It builds the image, starts
  a dry-run stack on a Docker-assigned 127.0.0.1 port with data in that worktree's
  `./data/preview`, and returns once the healthcheck passes. It needs no `.env`.
- Verify what the change claims: `docker compose ls` and
  `docker inspect --format '{{.State.Health.Status}}' <container>` for health,
  `curl -fsS "$(./server.sh preview url)/"` (or the path the change adds) for the web UI;
  the app has no `/healthz`.
- Always run `./server.sh preview down` from that same worktree when done, also after a
  failed `up` or a failed check. It removes the containers, network and image; the
  project name comes from the worktree folder and path, so it cannot hit another stack.
  `./server.sh preview list` shows leftovers; `down` each from its own folder. Never stop
  or remove containers by name pattern.
- Never run `./server.sh dev` or `./server.sh prod`, never set `APP_ENV=prod`, and leave
  every container and compose project that is not your own preview alone.
- Budget for the build: measured on this host, a first build with no layer cache took
  about 21 minutes (the Chromium and apt download) and a rebuild with warm layers about
  7 seconds. Start `up` early, give the command a long timeout or run it in the
  background, and expect that a change to `Dockerfile` above the Chromium install, or a
  `pyproject.toml`/`uv.lock` change, can bring the slow path back.
- A fresh `./data/preview` starts one dry-run crawl at boot, which reads the live sites
  and changes nothing, so it is acceptable when the change does not depend on run data.
  To avoid it, seed a finished run into the bind-mounted dir before `up`, as above:
  `mkdir -p data/preview && DATA_DIR=$PWD/data/preview uv run python -c "…"` (same
  snippet; needs `uv sync --frozen` in that worktree).
