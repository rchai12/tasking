"""MCP served over local HTTP on 127.0.0.1, guarded by the Hermes Keychain token."""

import hmac
from collections.abc import Awaitable, Callable

import uvicorn
from starlette.types import Receive, Scope, Send

from docket.config import Settings
from docket.mcp_server.server import build_server

MCP_PATH = "/mcp"

_BEARER = b"Bearer "
_UNAUTHORIZED_BODY = b'{"error":"unauthorized"}'
_WRONG_HOST_BODY = b'{"error":"wrong_host"}'

ASGIApp = Callable[[Scope, Receive, Send], Awaitable[None]]


def guard(app: ASGIApp, *, token: str, port: int) -> ASGIApp:
    allowed = {f"127.0.0.1:{port}".encode(), f"localhost:{port}".encode()}
    expected = token.encode()

    async def guarded(scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await app(scope, receive, send)
            return
        headers = dict(scope["headers"])
        host = headers.get(b"host")
        if host not in allowed:
            await _refuse(send, 400, _WRONG_HOST_BODY)
            return
        presented = headers.get(b"authorization")
        if (
            presented is None
            or not presented.startswith(_BEARER)
            or not hmac.compare_digest(presented[len(_BEARER) :], expected)
        ):
            await _refuse(send, 401, _UNAUTHORIZED_BODY, authenticate=True)
            return
        await app(scope, receive, send)

    return guarded


async def _refuse(send: Send, status: int, body: bytes, *, authenticate: bool = False) -> None:
    headers = [(b"content-type", b"application/json"), (b"cache-control", b"no-store")]
    if authenticate:
        headers.append((b"www-authenticate", b"Bearer"))
    await send({"type": "http.response.start", "status": status, "headers": headers})
    await send({"type": "http.response.body", "body": body})


def build_mcp_app(settings: Settings, token: str) -> ASGIApp:
    built = build_server(settings)
    app = built.streamable_http_app(streamable_http_path=MCP_PATH, stateless_http=True)
    return guard(app, token=token, port=settings.mcp_port)


def make_listener(app: ASGIApp, port: int) -> uvicorn.Server:
    return uvicorn.Server(
        uvicorn.Config(
            app,
            host="127.0.0.1",
            port=port,
            lifespan="on",
            access_log=False,
            server_header=False,
            proxy_headers=False,
            log_level="warning",
        )
    )
