"""Phase 4a: `docket run` says where MCP is served, or that it is not served at all."""

import pytest
import uvicorn

from docket import mcp_http
from docket.clients import issue_token
from tests.fakes import FakeKeychain
from tests.support import run

MARK = "Phase 4a given test: remove this marker"
MARK_4B = "Phase 4b given test: remove this marker"
SERVING = "Serving on http://127.0.0.1:8767"
WAITING = "Reminders are queued for Hermes to claim."
NO_MCP = "MCP is not served: run docket clients add hermes."


class Listener:
    """A listener that stops at once, so `docket run` returns as soon as the API returns."""

    def __init__(self) -> None:
        self.should_exit = False

    def run(self) -> None:
        return None


@pytest.fixture
def ran(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, object]]:
    calls: list[dict[str, object]] = []
    monkeypatch.setattr(uvicorn, "run", lambda app, **kwargs: calls.append(kwargs))
    monkeypatch.setattr(mcp_http, "make_listener", lambda app, port: Listener())
    monkeypatch.setenv("DOCKET_TIME_ZONE", "America/New_York")
    return calls


@pytest.mark.xfail(reason=MARK_4B, strict=True)
def test_run_says_where_mcp_is_served(fake_keychain: FakeKeychain, ran: list) -> None:
    issue_token("email")
    issue_token("hermes")
    result = run("run")
    assert (result.exit_code, result.stderr) == (0, "")
    assert result.stdout.splitlines() == [SERVING, "MCP on http://127.0.0.1:8768/mcp", WAITING]
    assert [(call["host"], call["port"]) for call in ran] == [("127.0.0.1", 8767)]


@pytest.mark.xfail(reason=MARK_4B, strict=True)
def test_run_says_mcp_is_not_served_without_a_hermes_token(
    fake_keychain: FakeKeychain, ran: list
) -> None:
    issue_token("email")
    result = run("run")
    assert (result.exit_code, result.stderr) == (0, "")
    assert result.stdout.splitlines() == [SERVING, NO_MCP, WAITING]


@pytest.mark.xfail(reason=MARK_4B, strict=True)
def test_run_takes_the_mcp_port_from_the_setting(
    fake_keychain: FakeKeychain, ran: list, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DOCKET_MCP_PORT", "9321")
    issue_token("email")
    issue_token("hermes")
    result = run("run")
    assert (result.exit_code, result.stderr) == (0, "")
    assert result.stdout.splitlines() == [SERVING, "MCP on http://127.0.0.1:9321/mcp", WAITING]


def test_run_refuses_a_bad_mcp_port(
    fake_keychain: FakeKeychain, ran: list, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DOCKET_MCP_PORT", "80")
    issue_token("email")
    issue_token("hermes")
    result = run("run")
    assert (result.exit_code, result.stdout, result.stderr) == (
        1,
        "",
        "DOCKET_MCP_PORT must be 1024 to 65535\n",
    )
    assert ran == []
