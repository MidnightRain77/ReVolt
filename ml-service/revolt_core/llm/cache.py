"""Redis cache for identical LLM requests, with an in-process fallback (CLAUDE.md §15).

The cache key is the hash of the canonical input JSON, the audience and the prompt/provider
version, so a prompt edit or a model switch can never serve text written under different rules.
"""

from __future__ import annotations

import hashlib
import json
import logging
import threading
import time
from typing import Any

__all__ = ["TextCache"]

logger = logging.getLogger(__name__)


def cache_key(*parts: Any) -> str:
    """A stable SHA-256 key over JSON-serialisable parts."""
    payload = json.dumps(parts, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class TextCache:
    """Get/set text by key, using Redis when reachable and a bounded dict otherwise.

    Redis failures are logged once per call at debug level and treated as misses: the cache must
    never be a reason an explanation fails.
    """

    def __init__(self, url: str | None, ttl_s: int = 86_400, max_entries: int = 512) -> None:
        self._ttl_s = ttl_s
        self._max_entries = max_entries
        self._local: dict[str, tuple[float, str]] = {}
        self._lock = threading.Lock()
        self._redis = None
        self.hits = 0
        self.misses = 0
        if url:
            try:
                import redis

                self._redis = redis.Redis.from_url(
                    url,
                    socket_timeout=0.5,
                    socket_connect_timeout=0.5,
                    decode_responses=True,
                )
            except Exception as exc:  # noqa: BLE001 — a cache is optional
                logger.warning("Redis cache unavailable (%s); using the in-process cache", exc)

    def get(self, key: str) -> str | None:
        if self._redis is not None:
            try:
                value = self._redis.get(f"revolt:llm:{key}")
                if value is not None:
                    self.hits += 1
                    return value
                self.misses += 1
                return None
            except Exception as exc:  # noqa: BLE001
                logger.debug("Redis get failed (%s); falling back", exc)
                self._redis = None
        with self._lock:
            entry = self._local.get(key)
            if entry is None or entry[0] < time.monotonic():
                self._local.pop(key, None)
                self.misses += 1
                return None
            self.hits += 1
            return entry[1]

    def set(self, key: str, value: str) -> None:
        if not value:
            return
        if self._redis is not None:
            try:
                self._redis.set(f"revolt:llm:{key}", value, ex=self._ttl_s)
                return
            except Exception as exc:  # noqa: BLE001
                logger.debug("Redis set failed (%s); falling back", exc)
                self._redis = None
        with self._lock:
            if len(self._local) >= self._max_entries:
                oldest = min(self._local, key=lambda k: self._local[k][0])
                self._local.pop(oldest, None)
            self._local[key] = (time.monotonic() + self._ttl_s, value)

    def clear(self) -> None:
        with self._lock:
            self._local.clear()
        if self._redis is not None:
            try:
                for key in self._redis.scan_iter("revolt:llm:*"):
                    self._redis.delete(key)
            except Exception:  # noqa: BLE001
                pass
