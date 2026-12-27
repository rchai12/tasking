"""Phase 4a: the MCP app over local HTTP, its token guard and its uvicorn listener.

The guard is driven as a plain ASGI application, so these tests need no socket. One fixture
starts the real listener on a free port of 127.0.0.1 with a synthetic Keychain token.
"""

import asyncio
import json
import socket
import threading
import time as timing
from collections.abc import Callable, Iterator

import httpx2
import pytest

from docket import mcp_http
from docket.clients import issue_token
from docket.config import get_settings
from tests.fakes import FakeKeychain

MARK = "Phase 4a given test: remove this marker"
MARK_4B = "Phase 4b given test: remove this marker"
MARK_4C = "Phase 4c given test: remove this marker"
MARK_4D = "Phase 4d given test: remove this marker"
TOKEN = "synthetic-hermes-token-4a"
GUARD_PORT = 8768
WAIT = 15.0
TOOLS = [
    "acknowledge",
    "cancel_task",
    "change_deadline",
    "claim_sends",
    "complete_task",
    "create_task",
    "get_status",
    "get_task",
    "list_sends",
    "list_tasks",
    "plan_work_time",
    "report_failed",
    "snooze_task",
]


def recorder() -> tuple[Callable, list[str]]:
    """An inner application that answers 204 and records the scope types it was given."""
    seen: list[str] = []

    async def inner(scope: dict, receive: Callable, send: Callable) -> None:
        seen.append(scope["type"])
        if scope["type"] != "http":
            return
        await send({"type": "http.response.start", "status": 204, "headers": []})
        await send({"type": "http.response.body", "body": b""})

    return inner, seen


def asked(
    app: Callable, *, authorization: bytes | None = None, host: bytes = b"127.0.0.1:8768"
) -> dict:
    """One POST to the MCP path through `app`, as uvicorn would deliver it."""
    headers = [(b"host", host), (b"content-type", b"application/json")]
    if authorization is not None:
        headers.append((b"authorization", authorization))
    scope = {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.3"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": mcp_http.MCP_PATH,
        "raw_path": mcp_http.MCP_PATH.encode(),
        "query_string": b"",
        "root_path": "",
        "headers": headers,
        "client": ("127.0.0.1", 54321),
        "server": ("127.0.0.1", GUARD_PORT),
    }
    sent: list[dict] = []

    async def receive() -> dict:
        return {"type": "http.request", "body": b"{}", "more_body": False}

    async def send(message: dict) -> None:
        sent.append(message)

    asyncio.run(app(scope, receive, send))
    return {
        "status": sent[0]["status"],
        "headers": {key.decode().lower(): value.decode() for key, value in sent[0]["headers"]},
        "body": b"".join(message.get("body", b"") for message in sent[1:]),
        "messages": sent,
    }


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def answered(text: str) -> dict:
    """The first JSON object of an SSE body, or of a plain JSON body."""
    for line in text.splitlines():
        if line.startswith("data:"):
            return json.loads(line[len("data:") :].strip())
    return json.loads(text)


@pytest.fixture
def listening(
    monkeypatch: pytest.MonkeyPatch, fake_keychain: FakeKeychain
) -> Iterator[tuple[int, str]]:
    """The real MCP listener on a free port of 127.0.0.1, with a real Hermes token."""
    monkeypatch.setenv("DOCKET_TIME_ZONE", "America/New_York")
    port = free_port()
    monkeypatch.setenv("DOCKET_MCP_PORT", str(port))
    token = issue_token("hermes")
    listener = mcp_http.make_listener(mcp_http.build_mcp_app(get_settings(), token), port)
    thread = threading.Thread(target=listener.run, name="given-test-4a-listener")
    thread.start()
    deadline = timing.monotonic() + WAIT
    while not listener.started and timing.monotonic() < deadline:
        timing.sleep(0.01)
    if not listener.started:
        listener.should_exit = True
        thread.join(WAIT)
        raise AssertionError(f"the listener did not start within {WAIT:.0f} seconds")
    try:
        yield port, token
    finally:
        listener.should_exit = True
        thread.join(WAIT)


def test_the_guard_passes_an_authorized_request_to_the_mcp_app() -> None:
    inner, seen = recorder()
    guarded = mcp_http.guard(inner, token=TOKEN, port=GUARD_PORT)
    answer = asked(guarded, authorization=f"Bearer {TOKEN}".encode())
    assert (answer["status"], seen) == (204, ["http"])


@pytest.mark.parametrize(
    "authorization",
    [
        None,
        b"",
        b"Bearer ",
        b"Bearer synthetic-wrong-token-4a",
        f"Bearer {TOKEN}x".encode(),
        f"Bearer  {TOKEN}".encode(),
        f"bearer {TOKEN}".encode(),
        TOKEN.encode(),
        f"Basic {TOKEN}".encode(),
        "Bearer tøken".encode(),
    ],
    ids=[
        "absent",
        "empty",
        "nothing-after-bearer",
        "another-token",
        "one-character-too-many",
        "an-extra-space",
        "lower-case-scheme",
        "no-scheme",
        "another-scheme",
        "not-ascii",
    ],
)
def test_the_guard_refuses_a_missing_or_wrong_token(authorization: bytes | None) -> None:
    inner, seen = recorder()
    guarded = mcp_http.guard(inner, token=TOKEN, port=GUARD_PORT)
    answer = asked(guarded, authorization=authorization)
    assert answer["status"] == 401
    assert json.loads(answer["body"]) == {"error": "unauthorized"}
    assert answer["headers"]["www-authenticate"] == "Bearer"
    assert answer["headers"]["cache-control"] == "no-store"
    assert seen == []


@pytest.mark.parametrize(
    "host",
    [b"example.com", b"127.0.0.1:9999", b"127.0.0.1", b"localhost", b"docket.local:8768", b""],
    ids=["elsewhere", "another-port", "no-port", "no-port-name", "another-name", "empty"],
)
def test_the_guard_refuses_another_host_before_it_looks_at_the_token(host: bytes) -> None:
    inner, seen = recorder()
    guarded = mcp_http.guard(inner, token=TOKEN, port=GUARD_PORT)
    answer = asked(guarded, authorization=f"Bearer {TOKEN}".encode(), host=host)
    assert answer["status"] == 400
    assert json.loads(answer["body"]) == {"error": "wrong_host"}
    assert answer["headers"]["cache-control"] == "no-store"
    assert "www-authenticate" not in answer["headers"]
    assert seen == []


@pytest.mark.parametrize("host", [b"127.0.0.1:8768", b"localhost:8768"])
def test_the_guard_takes_either_name_of_this_machine(host: bytes) -> None:
    inner, seen = recorder()
    guarded = mcp_http.guard(inner, token=TOKEN, port=GUARD_PORT)
    answer = asked(guarded, authorization=f"Bearer {TOKEN}".encode(), host=host)
    assert (answer["status"], seen) == (204, ["http"])


def test_the_guard_forwards_the_lifespan_scope_so_the_session_manager_starts() -> None:
    inner, seen = recorder()
    guarded = mcp_http.guard(inner, token=TOKEN, port=GUARD_PORT)

    async def receive() -> dict:
        return {"type": "lifespan.startup"}

    async def send(message: dict) -> None:
        raise AssertionError(f"the guard answered the lifespan itself: {message}")

    asyncio.run(guarded({"type": "lifespan"}, receive, send))
    assert seen == ["lifespan"]


def test_a_refusal_never_carries_the_token() -> None:
    inner, _ = recorder()
    guarded = mcp_http.guard(inner, token=TOKEN, port=GUARD_PORT)
    answer = asked(guarded, authorization=b"Bearer synthetic-wrong-token-4a")
    assert TOKEN not in repr(answer["messages"])
    assert answer["body"] == b'{"error":"unauthorized"}'


def test_the_listener_binds_only_this_machine_and_runs_the_lifespan() -> None:
    inner, _ = recorder()
    listener = mcp_http.make_listener(inner, 9123)
    assert (listener.config.host, listener.config.port) == ("127.0.0.1", 9123)
    assert listener.config.lifespan == "on"
    assert listener.config.access_log is False
    assert listener.started is False


@pytest.mark.xfail(reason=MARK_4D, strict=True)
def test_hermes_lists_the_thirteen_tools_over_http(listening: tuple[int, str]) -> None:
    port, token = listening

    async def run() -> list[str]:
        from mcp.client import Client
        from mcp.client.streamable_http import streamable_http_client

        url = f"http://127.0.0.1:{port}{mcp_http.MCP_PATH}"
        async with httpx2.AsyncClient(headers={"Authorization": f"Bearer {token}"}) as opened:
            async with Client(streamable_http_client(url, http_client=opened)) as client:
                listed = await client.list_tools()
        return sorted(tool.name for tool in listed.tools)

    assert asyncio.run(asyncio.wait_for(run(), WAIT)) == TOOLS


@pytest.mark.parametrize("sent", [None, "synthetic-wrong-token-4a"], ids=["none", "wrong"])
def test_the_real_listener_refuses_a_request_without_the_token(
    listening: tuple[int, str], sent: str | None
) -> None:
    port, _ = listening
    headers = {"Accept": "application/json, text/event-stream"}
    if sent is not None:
        headers["Authorization"] = f"Bearer {sent}"
    answer = httpx2.post(
        f"http://127.0.0.1:{port}{mcp_http.MCP_PATH}",
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
        headers=headers,
        timeout=WAIT,
    )
    assert (answer.status_code, answer.json()) == (401, {"error": "unauthorized"})
    assert answer.headers["www-authenticate"] == "Bearer"


@pytest.mark.xfail(reason=MARK_4D, strict=True)
def test_a_call_carries_no_session_because_the_listener_is_stateless(
    listening: tuple[int, str],
) -> None:
    """`tools/list` alone, with no `initialize` before it and no session id to carry.

    Stateless is the only mode in which that works: the manager builds the transport with
    `mcp_session_id=None` and a born-ready connection, so nothing is tracked between calls.
    No `MCP-Protocol-Version` header is sent, because one outside the handshake set would
    route the request past the stateless and stateful split altogether.
    """
    port, token = listening
    answer = httpx2.post(
        f"http://127.0.0.1:{port}{mcp_http.MCP_PATH}",
        json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/json, text/event-stream",
        },
        timeout=WAIT,
    )
    assert (answer.status_code, "mcp-session-id" in answer.headers) == (200, False)
    assert sorted(tool["name"] for tool in answered(answer.text)["result"]["tools"]) == TOOLS
