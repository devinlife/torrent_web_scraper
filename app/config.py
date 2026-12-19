import os
from pathlib import Path
from urllib.parse import urlsplit

# local and preview run every crawl as a dry run (no Transmission adds, no site URL changes); only prod downloads.
APP_ENV: str = os.environ.get("APP_ENV", "local")
if APP_ENV not in ("local", "preview", "prod"):
    raise RuntimeError(f"APP_ENV must be local, preview or prod, got {APP_ENV!r}")
RELEASE_TAG = os.environ.get("RELEASE_TAG", "unversioned")
RELEASE_SHA = os.environ.get("RELEASE_SHA", "")
DRY_RUN: bool = APP_ENV != "prod"
# Shown in the UI; a preview names its worktree so parallel previews can be told apart.
PREVIEW_NAME: str = os.environ.get("PREVIEW_NAME", "")
ENV_LABEL: str = f"{APP_ENV} {PREVIEW_NAME}".strip() if APP_ENV == "preview" else APP_ENV
DATA_DIR: Path = Path(os.environ.get("DATA_DIR", f"./data/{APP_ENV}"))
DB_PATH: Path = DATA_DIR / "app.db"


def required(name: str) -> str:
    value = os.environ.get(name, "")
    if not value.strip():
        raise RuntimeError(f"{name} is required")
    return value


def transmission_settings() -> tuple[str, str, str]:
    # The RPC client appends /rpc. Accept legacy URLs that already include it.
    url = required("TRANSMISSION_URL").rstrip("/").removesuffix("/rpc")
    try:
        endpoint = urlsplit(url)
        if (endpoint.scheme not in ("http", "https") or not endpoint.hostname
                or endpoint.username is not None or endpoint.query or endpoint.fragment
                or endpoint.port == 0 or any(c.isspace() for c in url)):
            raise ValueError
    except ValueError:
        raise RuntimeError("Invalid TRANSMISSION_URL") from None

    return url, required("TRANSMISSION_USER"), required("TRANSMISSION_PASSWORD")


TRANSMISSION_URL, TRANSMISSION_USER, TRANSMISSION_PASSWORD = (
    ("", "", "") if DRY_RUN else transmission_settings()
)
DOCTOR_ENABLED = not DRY_RUN and any(
    os.environ.get(key, "").strip() for key in ("CLAUDE_CODE_OAUTH_TOKEN", "ANTHROPIC_API_KEY")
)
