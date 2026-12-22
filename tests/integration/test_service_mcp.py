"""Phase 4a: `run_service` runs the MCP listener beside the API, and stops it on the way out."""

import threading
import time as timing

import pytest

from docket import mcp_http, server
from docket.clients import issue_token
from docket.config import ConfigError, get_settings
from docket.server import ServeError
from tests.fakes import FakeKeychain
from tests.notifier_cases import SyntheticBug

MARK = "Phase 4a given test: remove this marker"
MCP = "docket-mcp"
SERVING = "Serving on http://127.0.0.1:8767"
MCP_LINE = "MCP on http://127.0.0.1:8768/mcp"
WAITING = "Reminders are not sent until Discord is connected."
NO_MCP = "MCP is not served: run docket clients add hermes."
APP = "synthetic-mcp-app-4a"


class FakeListener:
    """A uvicorn server as `run_service` uses it: it runs until `should_exit` is set."""

    def __init__(self) -> None:
        self.should_exit = False
        self.running = threading.Event()
        self.thread: str | None = None

    def run(self) -> None:
        self.thread = threading.current_thread().name
        self.running.set()
        while not self.should_exit:
            timing.sleep(0.01)


class Doubles:
    """What `run_service` asked `mcp_http` for: the ports it built for, the listeners it made."""

    def __init__(self) -> None:
        self.ports: list[int] = []
        self.threads: list[str] = []
        self.made: list[tuple[object, int]] = []
        self.listeners: list[FakeListener] = []

    def build_mcp_app(self, settings, token: str) -> str:
        self.ports.append(settings.mcp_port)
        self.threads.append(threading.current_thread().name)
        return APP

    def make_listener(self, app: object, port: int) -> FakeListener:
        self.made.append((app, port))
        listener = FakeListener()
        self.listeners.append(listener)
        return listener

    def first(self) -> FakeListener:
        assert self.listeners[0].running.wait(15), "the listener thread never ran"
        return self.listeners[0]

    def stopped(self) -> list[bool]:
        return [listener.should_exit for listener in self.listeners]


@pytest.fixture
def ready(monkeypatch: pytest.MonkeyPatch, fake_keychain: FakeKeychain) -> None:
    monkeypatch.setenv("DOCKET_TIME_ZONE", "UTC")
    issue_token("email")


@pytest.fixture
def doubles(monkeypatch: pytest.MonkeyPatch) -> Doubles:
    found = Doubles()
    monkeypatch.setattr(mcp_http, "build_mcp_app", found.build_mcp_app)
    monkeypatch.setattr(mcp_http, "make_listener", found.make_listener)
    return found


def mcp_alive() -> bool:
    return any(thread.name == MCP for thread in threading.enumerate())


@pytest.mark.xfail(reason=MARK, strict=True)
def test_without_a_hermes_token_no_listener_runs(
    ready: None, doubles: Doubles, monkeypatch: pytest.MonkeyPatch
) -> None:
    from docket import service

    served = []
    monkeypatch.setattr(server, "run_app", lambda app, port: served.append(mcp_alive()))
    said = []
    service.run_service(get_settings(), notifier=None, say=said.append)
    assert served == [False]
    assert said == [SERVING, NO_MCP, WAITING]
    assert (doubles.ports, doubles.made) == ([], [])


@pytest.mark.xfail(reason=MARK, strict=True)
def test_with_a_hermes_token_the_listener_runs_beside_the_api(
    ready: None,
    doubles: Doubles,
    fake_keychain: FakeKeychain,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from docket import service

    issue_token("hermes")
    served = []

    def serve(app, port) -> None:
        doubles.first()
        served.append((port, mcp_alive()))

    monkeypatch.setattr(server, "run_app", serve)
    said = []
    service.run_service(get_settings(), notifier=None, say=said.append)
    assert served == [(8767, True)]
    assert said == [SERVING, MCP_LINE, WAITING]
    assert doubles.made == [(APP, 8768)]
    assert [listener.thread for listener in doubles.listeners] == [MCP]


@pytest.mark.xfail(reason=MARK, strict=True)
def test_the_listener_is_stopped_and_joined_when_the_server_returns(
    ready: None,
    doubles: Doubles,
    fake_keychain: FakeKeychain,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from docket import service

    issue_token("hermes")

    def serve(app, port) -> None:
        doubles.first()

    monkeypatch.setattr(server, "run_app", serve)
    service.run_service(get_settings(), notifier=None, say=lambda line: None)
    assert doubles.stopped() == [True]
    assert not mcp_alive()


@pytest.mark.xfail(reason=MARK, strict=True)
def test_an_api_that_fails_still_stops_the_listener(
    ready: None,
    doubles: Doubles,
    fake_keychain: FakeKeychain,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from docket import service

    issue_token("hermes")

    def serve(app, port) -> None:
        doubles.first()
        raise SyntheticBug()

    monkeypatch.setattr(server, "run_app", serve)
    with pytest.raises(SyntheticBug):
        service.run_service(get_settings(), notifier=None, say=lambda line: None)
    assert doubles.stopped() == [True]
    assert not mcp_alive()


@pytest.mark.xfail(reason=MARK, strict=True)
def test_the_mcp_app_is_built_on_the_main_thread_before_a_line_is_said(
    ready: None,
    doubles: Doubles,
    fake_keychain: FakeKeychain,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from docket import service

    issue_token("hermes")

    def serve(app, port) -> None:
        doubles.first()

    monkeypatch.setattr(server, "run_app", serve)
    said: list[str] = []
    service.run_service(get_settings(), notifier=None, say=said.append)
    assert doubles.threads == [threading.main_thread().name]
    assert said == [SERVING, MCP_LINE, WAITING]


@pytest.mark.xfail(reason=MARK, strict=True)
@pytest.mark.parametrize(
    ("setup", "error", "message"),
    [
        ("no-zone", ConfigError, "DOCKET_TIME_ZONE is not set"),
        ("no-clients", ServeError, "No clients yet: run docket clients add email."),
    ],
    ids=["no-zone", "no-clients"],
)
def test_a_service_that_cannot_start_builds_no_listener(
    ready: None,
    doubles: Doubles,
    fake_keychain: FakeKeychain,
    monkeypatch: pytest.MonkeyPatch,
    setup: str,
    error: type[Exception],
    message: str,
) -> None:
    from docket import service

    issue_token("hermes")
    if setup == "no-zone":
        monkeypatch.delenv("DOCKET_TIME_ZONE")
    else:
        fake_keychain.secrets.clear()
    served, said = [], []
    monkeypatch.setattr(server, "run_app", lambda app, port: served.append(port))
    with pytest.raises(error) as raised:
        service.run_service(get_settings(), notifier=None, say=said.append)
    assert str(raised.value) == message
    assert (served, said, doubles.ports, doubles.made) == ([], [], [], [])
    assert not mcp_alive()
