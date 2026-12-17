"""Errors that reach the visitor: plain English, with an error id for the logs (FORECAST_STUDIO.md section 7)."""

from __future__ import annotations

import logging
import uuid

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

log = logging.getLogger("forecast-api")


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str, headers: dict[str, str] | None = None):
        super().__init__(message)
        self.status, self.code, self.message, self.headers = status, code, message, headers or {}


class DataUnavailable(Exception):
    """The database could not be read. The cause is chained (`raise DataUnavailable from exc`) and only goes to the log."""


def new_error_id() -> str:
    return uuid.uuid4().hex[:12]


def body(code: str, message: str, error_id: str) -> dict[str, str]:
    return {"code": code, "message": message, "errorId": error_id}


def install(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def api_error(request: Request, exc: ApiError) -> JSONResponse:
        error_id = new_error_id()
        request.state.error_id = error_id
        return JSONResponse(status_code=exc.status, content=body(exc.code, exc.message, error_id), headers=exc.headers)

    @app.exception_handler(DataUnavailable)
    async def data_unavailable(request: Request, exc: DataUnavailable) -> JSONResponse:
        error_id = new_error_id()
        request.state.error_id = error_id
        cause = exc.__cause__
        log.error("error_id=%s path=%s %s: %s", error_id, request.url.path, type(cause).__name__, cause)
        return JSONResponse(
            status_code=503,
            content=body("data_unavailable", "The forecast engine could not read the data. Please try again in a moment.", error_id),
        )

    @app.exception_handler(RequestValidationError)
    async def invalid_input(request: Request, exc: RequestValidationError) -> JSONResponse:
        error_id = new_error_id()
        request.state.error_id = error_id
        # Where and why only: the submitted values are not echoed back.
        problems = [f"{'.'.join(str(p) for p in e['loc'][1:]) or 'request'}: {e['msg']}" for e in exc.errors()[:3]]
        log.info("error_id=%s path=%s invalid input: %s", error_id, request.url.path, "; ".join(problems))
        return JSONResponse(
            status_code=422,
            content=body("invalid_input", "Some values are not valid: " + "; ".join(problems), error_id),
        )

    @app.exception_handler(Exception)
    async def unexpected(request: Request, exc: Exception) -> JSONResponse:
        error_id = new_error_id()
        request.state.error_id = error_id
        log.error("error_id=%s path=%s unexpected %s: %s", error_id, request.url.path, type(exc).__name__, exc, exc_info=exc)
        return JSONResponse(
            status_code=500,
            content=body(
                "internal_error", "Something went wrong on our side. Please try again; if it keeps happening, quote the error id.", error_id
            ),
        )
