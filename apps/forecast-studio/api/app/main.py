"""Forecast Studio API: health, bootstrap, sessions, calculate, context, drafts, P&L, export, baseline, adjustments, scenarios, cash."""

from __future__ import annotations

import json
import logging
import os
import threading
import time
from contextlib import asynccontextmanager

from fastapi import APIRouter, Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from . import (
    ENGINE_VERSION,
    ai_api,
    baseline_api,
    bootstrap,
    calc_api,
    cash_api,
    context,
    context_api,
    db,
    drafts,
    errors,
    export,
    pl_api,
    publish_api,
    saved_drafts,
    scenarios_api,
    sessions,
    settings,
    turnstile,
    versions_api,
    view_api,
)
from .errors import ApiError, DataUnavailable
from .ratelimit import DbLimiter, MemoryLimiter

settings.load_env()
log = logging.getLogger("forecast-api")
PREFIX = "/api/forecast"


class Health(BaseModel):
    status: str
    engineVersion: str


class Bootstrap(BaseModel):
    asOfMonth: str  # yyyy-mm, from demo.SyntheticDataNotice.ActualsThrough
    asOfDate: str  # the month-end date, yyyy-mm-dd
    lastActualRevenue: float  # EUR, all revenue accounts, actual scenario, as-of month
    currency: str = "EUR"
    syntheticData: bool = True


class SessionRequest(BaseModel):
    turnstileToken: str = Field(min_length=1, max_length=2048)


class SessionResponse(BaseModel):
    sessionToken: str


router = APIRouter(prefix=PREFIX)
_open_limiter: MemoryLimiter | None = None


def open_route_guard(request: Request) -> None:
    """A per-replica brake on the routes that need no session, so a flood does not turn into database work."""
    global _open_limiter
    limit = settings.limit_open_routes_per_minute()
    if _open_limiter is None or _open_limiter.limit != limit:
        _open_limiter = MemoryLimiter(limit)
    _open_limiter.hit(sessions.client_ip(request))


@router.get("/health", response_model=Health, dependencies=[Depends(open_route_guard)])
def health() -> Health:
    """Liveness only: it does not touch the database, so it also serves to wake the app after a quiet period."""
    return Health(status="ok", engineVersion=ENGINE_VERSION)


@router.get("/bootstrap", response_model=Bootstrap, dependencies=[Depends(open_route_guard)])
def get_bootstrap() -> Bootstrap:
    try:
        as_of, revenue = bootstrap.read_as_of_and_revenue()
    except Exception as exc:
        raise DataUnavailable from exc
    return Bootstrap(asOfMonth=as_of.strftime("%Y-%m"), asOfDate=as_of.isoformat(), lastActualRevenue=float(revenue))


@router.post("/session", response_model=SessionResponse)
def start_session(body: SessionRequest, request: Request) -> SessionResponse:
    """Turnstile is checked once; the answer is a random session token the browser sends as `Authorization: Bearer`."""
    digest = sessions.ip_hash(sessions.client_ip(request))
    request.state.ip_digest = digest
    try:
        with db.connection() as conn:  # every attempt counts, so this route cannot be used to hammer Cloudflare
            DbLimiter(conn).hit(f"session:{digest}", 3600, settings.limit_session_start_per_hour())
    except ApiError:
        raise
    except Exception as exc:
        raise DataUnavailable from exc
    turnstile.verify(body.turnstileToken)
    try:
        with db.connection() as conn:
            token = sessions.create(conn, digest)
    except Exception as exc:
        raise DataUnavailable from exc
    request.state.session_id = token
    return SessionResponse(sessionToken=token)


router.include_router(ai_api.router)
router.include_router(baseline_api.router)
router.include_router(calc_api.router)
router.include_router(context_api.router)
router.include_router(drafts.router)
router.include_router(saved_drafts.router)
router.include_router(export.router)
router.include_router(pl_api.router)
router.include_router(scenarios_api.router)
router.include_router(cash_api.router)
router.include_router(publish_api.router)
router.include_router(versions_api.router)
router.include_router(view_api.router)


def warm_up() -> None:
    """Opens the first database connection and reads the data context while the platform is still routing traffic to the new replica
    (a cold start measured 25.8 to 32.5 s in 4.1a; the first real request then finds the context ready). Never raises: if the
    database is not reachable yet, the first request simply does the work, as before."""
    started = time.perf_counter()
    try:
        context.get()
        outcome = "ok"
    except Exception as exc:  # noqa: BLE001  (a failed warm-up must not stop the app)
        outcome = type(exc).__name__
    log.info(json.dumps({"event": "warmup", "result": outcome, "ms": round((time.perf_counter() - started) * 1000, 1)}))


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if os.environ.get("FINANCEHUB_CONN") and os.environ.get("WARMUP", "1") != "0":
        threading.Thread(target=warm_up, name="warm-up", daemon=True).start()  # in the background: the server starts answering at once
    yield


def create_app() -> FastAPI:
    app = FastAPI(
        title="Forecast Studio API",
        version=ENGINE_VERSION,
        docs_url=None,
        redoc_url=None,
        openapi_url=f"{PREFIX}/openapi.json",
        lifespan=lifespan,
    )
    errors.install(app)
    origins = settings.cors_origins()
    if origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=origins,
            allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
            allow_headers=["Authorization", "Content-Type"],
            expose_headers=["Retry-After"],
        )

    @app.middleware("http")
    async def guard_and_log(request: Request, call_next):
        started = time.perf_counter()
        if request.method in ("POST", "PUT"):
            length = request.headers.get("content-length")
            if length is None or not length.isdigit():
                return _refuse(request, 411, "length_required", "The request must say how long it is.")
            if int(length) > settings.max_body_bytes():
                return _refuse(request, 413, "too_large", "That request is too large.")
        response = await call_next(request)
        state = request.state
        elapsed_ms = round((time.perf_counter() - started) * 1000, 1)
        response.headers["Server-Timing"] = f"app;dur={elapsed_ms}"  # the API's own time, so a client can tell it from the network
        log.info(
            json.dumps(
                {
                    "event": "request",
                    "method": request.method,
                    "path": request.url.path,
                    "status": response.status_code,
                    "ms": elapsed_ms,
                    "calcMs": getattr(state, "calc_ms", None),
                    "session": getattr(state, "session_id", "")[:8] or None,
                    "errorId": getattr(state, "error_id", None),
                }
            )
        )
        return response

    app.include_router(router)
    return app


def _refuse(request: Request, status: int, code: str, message: str) -> JSONResponse:
    error_id = errors.new_error_id()
    return JSONResponse(status_code=status, content=errors.body(code, message, error_id))


logging.basicConfig(level=logging.INFO, format="%(message)s")
app = create_app()
