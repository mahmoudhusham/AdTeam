"""Per-launch token + Host/Origin checks, so other websites on this machine can't call the API."""

from __future__ import annotations

import json
import secrets
from urllib.parse import parse_qs


def new_token() -> str:
    return secrets.token_urlsafe(32)


class LocalAuthMiddleware:
    """Pure ASGI middleware (safe for SSE streaming).

    - Host must be 127.0.0.1:<port> or localhost:<port> (blocks DNS rebinding).
    - If an Origin header is sent, it must be this app's own origin.
    - Every /api/ request needs the token: ``Authorization: Bearer <t>``, ``X-AdTeam-Token``,
      or ``?token=`` (EventSource can't set headers).
    Static files (the app's own code) are public; they hold no data.
    """

    def __init__(self, app, token: str, port_getter, allow_test_host: bool = False):
        self.app = app
        self.token = token
        self.port_getter = port_getter
        self.allow_test_host = allow_test_host

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope["headers"]}
        port = self.port_getter()
        allowed = {f"127.0.0.1:{port}", f"localhost:{port}"}
        if self.allow_test_host:
            allowed.add("testserver")
        host = headers.get("host", "")
        if host not in allowed:
            return await _deny(send, 403, "This address is not allowed.")
        origin = headers.get("origin")
        if origin and origin not in {f"http://{h}" for h in allowed}:
            return await _deny(send, 403, "Requests from other websites are not allowed.")
        if scope["path"].startswith("/api/"):
            qs = parse_qs(scope.get("query_string", b"").decode())
            auth = headers.get("authorization", "")
            supplied = (
                (auth[7:].strip() if auth.lower().startswith("bearer ") else None)
                or headers.get("x-adteam-token")
                or (qs.get("token") or [None])[0]
            )
            if not supplied or not secrets.compare_digest(
                supplied.encode("utf-8", "replace"), self.token.encode()
            ):
                return await _deny(send, 401, "Missing or wrong app token. Restart AdTeam.")
        return await self.app(scope, receive, send)


async def _deny(send, status: int, message: str):
    body = json.dumps({"error": message}).encode()
    await send({"type": "http.response.start", "status": status,
                "headers": [(b"content-type", b"application/json"),
                            (b"content-length", str(len(body)).encode())]})
    await send({"type": "http.response.body", "body": body})
