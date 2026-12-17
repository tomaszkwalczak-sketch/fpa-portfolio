"""Settings come only from environment variables (a local .env file is read when python-dotenv is installed)."""

from __future__ import annotations

import contextlib
import os
from pathlib import Path

API_DIR = Path(__file__).resolve().parents[1]
# api/app/settings.py -> repository root; the image keeps the same layout, so the same path works in Azure.
REPO_ROOT = Path(__file__).resolve().parents[4]


def load_env() -> None:
    with contextlib.suppress(ImportError):
        from dotenv import load_dotenv

        load_dotenv(API_DIR / ".env")


def connection_string() -> str:
    value = os.environ.get("FINANCEHUB_CONN", "").strip()
    if not value:
        raise RuntimeError("FINANCEHUB_CONN is not set (see apps/forecast-studio/api/.env.example).")
    return value


def cors_origins() -> list[str]:
    """Exact origins the browser may call from. Nothing else gets a CORS header (never '*')."""
    return [o.strip().rstrip("/") for o in os.environ.get("CORS_ORIGINS", "").split(",") if o.strip()]


# ----------------------------------------------------------------------------- sessions, Turnstile and rate limits (milestone 4.1a)


def _int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, "").strip() or default)
    except ValueError:
        return default


def turnstile_secret() -> str | None:
    """The Cloudflare Turnstile secret. In Azure it comes from Key Vault (a Container App secret reference); locally from .env
    (Cloudflare's published test secret). Never logged, never sent to the browser."""
    value = os.environ.get("TURNSTILE_SECRET", "").strip()
    return value or None


def turnstile_verify_url() -> str:
    return os.environ.get("TURNSTILE_VERIFY_URL", "").strip() or "https://challenges.cloudflare.com/turnstile/v0/siteverify"


# Rate limits (FORECAST_STUDIO.md section 6.4 and 7). Counted in app.RateLimit, so every replica sees the same numbers.
def limit_session_start_per_hour() -> int:
    return _int("LIMIT_SESSION_START_PER_HOUR", 5)  # per IP hash


def limit_calculate_per_minute() -> int:
    return _int("LIMIT_CALCULATE_PER_MINUTE", 120)  # per session


def limit_open_routes_per_minute() -> int:
    return _int("LIMIT_OPEN_PER_MINUTE", 60)  # per IP, in memory, on /health and /bootstrap (protects the database)


def max_body_bytes() -> int:
    return _int("MAX_BODY_BYTES", 512 * 1024)


# ----------------------------------------------------------------------------- milestone 4.1b


def limit_draft_per_minute() -> int:
    return _int("LIMIT_DRAFT_PER_MINUTE", 90)  # per session; the page saves at most once a second after the last change


def limit_export_per_minute() -> int:
    return _int("LIMIT_EXPORT_PER_MINUTE", 10)  # per session


def refresh_times() -> list[str]:
    """When Power BI refreshes (CET), for the Home footer. Set `REFRESH_TIMES` to change it (docs/DEPLOYMENT.md section 5)."""
    raw = os.environ.get("REFRESH_TIMES", "").strip() or "08:00,10:00,12:00,14:00,16:00,18:00,20:00,23:00"
    return [t.strip() for t in raw.split(",") if t.strip()]


# ----------------------------------------------------------------------------- milestone 4.7: publishing
# One visitor may publish 3 versions a day (plan.Setting Publish.MaxPerSessionPerDay, enforced by the procedure). A new browser
# session would start again, so the API also counts per network (a salted hash, deleted by the nightly cleanup) and in total.


def limit_publish_per_network_per_day() -> int:
    return _int("LIMIT_PUBLISH_PER_NETWORK_PER_DAY", 6)


def limit_publish_total_per_day() -> int:
    return _int("LIMIT_PUBLISH_TOTAL_PER_DAY", 30)


def limit_publish_attempts_per_minute() -> int:
    return _int("LIMIT_PUBLISH_ATTEMPTS_PER_MINUTE", 10)  # per session


# The "Publish to web" link of the report (docs/DEPLOYMENT.md section 11): public by design, not a secret.
_REPORT_URL = (
    "https://app.powerbi.com/view?r=eyJrIjoiNTE2NmFiMTMtMGM2OC00ZDAyLWI4ZmItNjRmYTEzY2ViZWU3IiwidCI6IjIyY2Q1ZTVmLTU1MWEtNGRkMC04NTY1LWQ3"
    "ODVjYzQyMjJiMyJ9&language=en-US"
)


def report_url() -> str:
    return os.environ.get("POWERBI_REPORT_URL", "").strip() or _REPORT_URL

# ----------------------------------------------------------------------------- milestone 4.8: AI
# The daily limits for everybody are the database settings AiDailyCap and AiDailyBudgetUsd (plan.Setting).


def anthropic_api_key() -> str | None:
    """The Claude API key. In Azure a Key Vault reference on the container app; without it the AI is off and the pages show their
    template text. Used only to build the client in app/ai_client.py: never logged, never sent to the browser."""
    value = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    return value or None


def limit_ai_per_session_per_hour() -> int:
    return _int("LIMIT_AI_PER_SESSION_PER_HOUR", 10)


def limit_ai_per_network_per_day() -> int:
    return _int("LIMIT_AI_PER_NETWORK_PER_DAY", 20)  # per salted IP hash: new browser sessions do not give new runs
