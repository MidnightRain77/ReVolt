"""Structured JSON logging for the ml-service (CLAUDE.md §13: "structured JSON logs").

One JSON object per line, with the request id, path and latency of every HTTP request. The
request id lives in a :class:`contextvars.ContextVar`, so it is attached to log records emitted
anywhere inside the request without threading it through function signatures.
"""

from __future__ import annotations

import json
import logging
from contextvars import ContextVar
from datetime import UTC, datetime
from typing import Any

__all__ = ["JsonFormatter", "request_id_var", "setup_logging"]

request_id_var: ContextVar[str] = ContextVar("request_id", default="-")

LOGGER_NAME = "revolt.ml_service"


class JsonFormatter(logging.Formatter):
    """Render a log record as one JSON object (timestamp, level, message, request id, fields)."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "request_id": getattr(record, "request_id", None) or request_id_var.get(),
        }
        fields = getattr(record, "fields", None)
        if isinstance(fields, dict):
            payload.update(fields)
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str, ensure_ascii=False)


def setup_logging(level: str = "INFO") -> None:
    """Install the JSON formatter on the root handler (idempotent, safe under 2 workers)."""
    root = logging.getLogger()
    root.setLevel(level)
    if any(isinstance(handler.formatter, JsonFormatter) for handler in root.handlers):
        return
    handler = logging.StreamHandler()
    handler.setFormatter(JsonFormatter())
    root.handlers = [handler]
    # uvicorn's own loggers should not print a second, non-JSON copy.
    for name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
        logging.getLogger(name).propagate = True
