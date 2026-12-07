"""The gateway client behind the MCP tools.

The MCP server never computes a number: it authenticates as the ReVolt service account (role
``AGENT``) and forwards each tool call to the gateway, which owns state, security and audit. One
bearer token is reused until it expires; a 401 triggers a single re-login so a token that expires
mid-session does not break the agent.
"""

from __future__ import annotations

import os
from typing import Any

import httpx

DEFAULT_GATEWAY_URL = "http://localhost:8080"
DEFAULT_TIMEOUT_SECONDS = 10.0


class GatewayError(RuntimeError):
    """A gateway tool call failed; the message is safe to show to the user."""

    def __init__(self, status: int, detail: str) -> None:
        super().__init__(f"ReVolt gateway answered {status}: {detail}")
        self.status = status
        self.detail = detail


class GatewayClient:
    """A tiny, synchronous client for ``/api/agent/*``.

    Credentials are resolved once, lazily: ``REVOLT_AGENT_TOKEN`` if set, otherwise the service
    account's email and password are exchanged for an access token at ``POST /api/auth/login``.
    """

    def __init__(
        self,
        base_url: str = DEFAULT_GATEWAY_URL,
        *,
        token: str | None = None,
        email: str | None = None,
        password: str | None = None,
        timeout: float = DEFAULT_TIMEOUT_SECONDS,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self._token = token if token else None
        self._email = email
        self._password = password
        self._timeout = timeout
        self._transport = transport
        self._http = httpx.Client(base_url=self.base_url, timeout=timeout, transport=transport)

    @classmethod
    def from_env(cls) -> GatewayClient:
        """Build the client from the documented environment variables."""
        return cls(
            os.environ.get("REVOLT_GATEWAY_URL", DEFAULT_GATEWAY_URL),
            token=os.environ.get("REVOLT_AGENT_TOKEN") or None,
            email=os.environ.get("REVOLT_AGENT_EMAIL") or None,
            password=os.environ.get("REVOLT_AGENT_PASSWORD") or None,
        )

    def close(self) -> None:
        self._http.close()

    # ------------------------------------------------------------------ auth

    def _access_token(self) -> str:
        if self._token:
            return self._token
        if not (self._email and self._password):
            raise GatewayError(
                401,
                "no agent credentials. Set REVOLT_AGENT_TOKEN, or REVOLT_AGENT_EMAIL and "
                "REVOLT_AGENT_PASSWORD (the service account seeded with SEED_AGENT_*).",
            )
        try:
            response = self._http.post(
                "/api/auth/login", json={"email": self._email, "password": self._password}
            )
        except httpx.HTTPError as exc:
            raise GatewayError(503, f"cannot reach the gateway at {self.base_url}: {exc}") from exc
        if response.status_code != 200:
            raise GatewayError(
                response.status_code,
                "agent login failed. Check SEED_AGENT_EMAIL / SEED_AGENT_PASSWORD.",
            )
        self._token = str(response.json()["accessToken"])
        return self._token

    # ------------------------------------------------------------------ calls

    def get(self, path: str, params: dict[str, Any] | None = None) -> Any:
        """GET a tool endpoint, re-authenticating once if the token has expired."""
        token = self._access_token()
        response = self._request(path, params, token)
        if response.status_code == 401:
            self._token = None
            self._token = self._access_token()
            response = self._request(path, params, self._token)
        if response.status_code >= 400:
            raise GatewayError(response.status_code, _problem_detail(response))
        return response.json()

    def _request(self, path: str, params: dict[str, Any] | None, token: str) -> httpx.Response:
        try:
            return self._http.get(
                path,
                params={key: value for key, value in (params or {}).items() if value is not None},
                headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
            )
        except httpx.HTTPError as exc:
            raise GatewayError(503, f"cannot reach the gateway at {self.base_url}: {exc}") from exc


def _problem_detail(response: httpx.Response) -> str:
    """Problem+json's detail/title, falling back to the status text."""
    try:
        body = response.json()
    except ValueError:
        return response.text[:200] or response.reason_phrase
    if isinstance(body, dict):
        detail = body.get("detail") or body.get("title")
        if isinstance(detail, str) and detail:
            return detail
    return response.reason_phrase
