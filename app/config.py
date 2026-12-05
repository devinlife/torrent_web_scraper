import os
from pathlib import Path

# dev and preview run every crawl as a dry run (no Transmission adds, no site URL changes); only prod downloads.
APP_ENV: str = os.environ.get("APP_ENV", "dev")
if APP_ENV not in ("dev", "preview", "prod"):
    raise RuntimeError(f"APP_ENV must be dev, preview or prod, got {APP_ENV!r}")
DRY_RUN: bool = APP_ENV != "prod"
# Shown in the UI; a preview names its worktree so parallel previews can be told apart.
PREVIEW_NAME: str = os.environ.get("PREVIEW_NAME", "")
ENV_LABEL: str = f"{APP_ENV} {PREVIEW_NAME}".strip() if APP_ENV == "preview" else APP_ENV
DATA_DIR: Path = Path(os.environ.get("DATA_DIR", "./data/dev"))
DB_PATH: Path = DATA_DIR / "app.db"
# Base URL (http://host:port/transmission); RPC is {base}/rpc, web UI {base}/web/. A legacy .../rpc value still works.
TRANSMISSION_URL: str = os.environ.get("TRANSMISSION_URL", "").rstrip("/").removesuffix("/rpc")
TRANSMISSION_USER: str = os.environ.get("TRANSMISSION_USER", "")
TRANSMISSION_PASSWORD: str = os.environ.get("TRANSMISSION_PASSWORD", "")
