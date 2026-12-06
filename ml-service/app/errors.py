"""RFC 7807 ``application/problem+json`` error responses (CLAUDE.md §13).

Every failure — a 404, a 422 validation error, a 413 oversized body, a 504 timeout or an
unhandled exception — has the same machine-readable shape, so the gateway never has to parse
HTML or guess at a schema::

    {"type": "about:blank", "title": "Request validation failed", "status": 422,
     "detail": "...", "instance": "/v1/estimate", "request_id": "..."}
"""

from __future__ import annotations

from http import HTTPStatus
from typing import Any

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.logging import request_id_var

__all__ = ["PROBLEM_JSON", "problem_response", "register_exception_handlers"]

PROBLEM_JSON = "application/problem+json"


def problem_response(
    request: Request,
    status_code: int,
    title: str,
    detail: str,
    *,
    problem_type: str = "about:blank",
    errors: list[dict[str, Any]] | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    """Build a ``problem+json`` response with the request id attached."""
    body: dict[str, Any] = {
        "type": problem_type,
        "title": title,
        "status": status_code,
        "detail": detail,
        "instance": request.url.path,
        "request_id": request_id_var.get(),
    }
    if errors is not None:
        body["errors"] = errors
    return JSONResponse(
        body,
        status_code=status_code,
        media_type=PROBLEM_JSON,
        headers=headers,
    )


def _title_for(status_code: int) -> str:
    try:
        return HTTPStatus(status_code).phrase
    except ValueError:
        return "Error"


def register_exception_handlers(app: Any) -> None:
    """Attach the three handlers that turn every failure into ``problem+json``."""

    @app.exception_handler(StarletteHTTPException)
    async def http_exception(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        detail = exc.detail if isinstance(exc.detail, str) else str(exc.detail)
        return problem_response(
            request,
            exc.status_code,
            _title_for(exc.status_code),
            detail,
            headers=getattr(exc, "headers", None),
        )

    @app.exception_handler(RequestValidationError)
    async def validation_exception(request: Request, exc: RequestValidationError) -> JSONResponse:
        errors = [
            {
                "location": ".".join(str(part) for part in error["loc"]),
                "message": error["msg"],
                "type": error["type"],
            }
            for error in exc.errors()
        ]
        first = errors[0] if errors else None
        detail = (
            f"{first['location']}: {first['message']}"
            if first
            else "The request body did not match the schema."
        )
        return problem_response(
            request,
            422,
            "Request validation failed",
            detail,
            problem_type="about:blank#validation",
            errors=errors,
        )

    @app.exception_handler(Exception)
    async def unhandled(request: Request, exc: Exception) -> JSONResponse:
        # The traceback is in the structured log; the client gets no internals.
        request.app.state.logger.exception(
            "unhandled exception", extra={"fields": {"path": request.url.path}}
        )
        return problem_response(
            request,
            500,
            "Internal server error",
            "The request could not be completed.",
        )
