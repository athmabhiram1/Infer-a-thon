"""Request-body size cap for the JSON POST routes (413 before parsing or any SIE call)."""
from __future__ import annotations

import json

MAX_BODY_BYTES = 512 * 1024  # the diff limit is 128 KiB; legitimate requests stay far below
_CAPPED_EXACT = frozenset({"/gate", "/gate/recheck", "/v1/github/pr"})
_PAYLOAD = json.dumps({"error": {
    "code": "payload_too_large",
    "message": f"request body exceeds {MAX_BODY_BYTES} bytes",
    "limit_bytes": MAX_BODY_BYTES,
}}).encode()


def _capped(scope) -> bool:
    if scope["type"] != "http" or scope.get("method") != "POST":
        return False
    path = scope.get("path", "")
    return path in _CAPPED_EXACT or path.startswith("/sre/")


class BodyCapMiddleware:
    """Pure ASGI middleware. Checks Content-Length, and buffers chunked or
    undeclared bodies up to the cap so an oversize stream is refused before the
    app parses it. Within the cap the buffered body is replayed unchanged."""

    def __init__(self, app, max_bytes: int = MAX_BODY_BYTES) -> None:
        self.app = app
        self.max_bytes = max_bytes

    async def _reject(self, send) -> None:
        await send({"type": "http.response.start", "status": 413, "headers": [
            (b"content-type", b"application/json"),
            (b"content-length", str(len(_PAYLOAD)).encode()),
        ]})
        await send({"type": "http.response.body", "body": _PAYLOAD})

    async def __call__(self, scope, receive, send):
        if not _capped(scope):
            await self.app(scope, receive, send)
            return
        for name, value in scope.get("headers", []):
            if name == b"content-length":
                try:
                    declared = int(value)
                except ValueError:
                    declared = 0
                if declared > self.max_bytes:
                    await self._reject(send)
                    return
        chunks: list[bytes] = []
        total = 0
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            body = message.get("body", b"")
            total += len(body)
            if total > self.max_bytes:
                await self._reject(send)
                return
            chunks.append(body)
            if not message.get("more_body", False):
                break
        replay = iter([{"type": "http.request", "body": b"".join(chunks), "more_body": False}])

        async def replayed():
            try:
                return next(replay)
            except StopIteration:
                return await receive()

        await self.app(scope, replayed, send)
