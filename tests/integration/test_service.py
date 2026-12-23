"""Phase 5g: `run_service` runs the API and, given a notifier, the reminder loop beside it."""

import signal
import threading
import time as timing
from datetime import UTC, datetime
from itertools import count
from pathlib import Path

import pytest

from docket import clock, core, ids, server, store
from docket.clients import issue_token
from docket.config import ConfigError, get_settings
from docket.deadlines import Deadline
from docket.server import ServeError
from docket.store import Store, StoreError
from tests.fakes import FakeKeychain
from tests.notifier_cases import FakeNotifier, SyntheticBug

MARK = "Phase 5g given test: remove this marker when docket run serves the API and the loop"
MARK_5I = "Phase 5i given test: remove this marker"
MARK_4B = "Phase 4b given test: remove this marker"
T0 = datetime(2026, 11, 20, 16, tzinfo=UTC)
OVERDUE = datetime(2026, 11, 19, 12, tzinfo=UTC)
LOOP = "docket-loop"
PRUNES = "docket-prune"


@pytest.fixture
def ready(monkeypatch: pytest.MonkeyPatch, fake_keychain: FakeKeychain) -> None:
    monkeypatch.setenv("DOCKET_TIME_ZONE", "UTC")
    monkeypatch.setattr(clock, "now", lambda: T0)
    keys = count(1)
    monkeypatch.setattr(ids, "new_id", lambda: f"k{next(keys)}")
    issue_token("email")


def database(tmp_path: Path) -> Path:
    return tmp_path / "data" / "docket.sqlite3"


def loop_alive() -> bool:
    return any(thread.name == LOOP for thread in threading.enumerate())


def first_pass(tmp_path: Path) -> None:
    """Wait, as a server would serve meanwhile, until the loop has recorded one pass."""
    deadline = timing.monotonic() + 10
    while timing.monotonic() < deadline:
        if database(tmp_path).exists():
            with Store(database(tmp_path)) as opened:
                if opened.loop_status() is not None:
                    return
        timing.sleep(0.01)
    raise AssertionError("the loop recorded no pass within 10 seconds")


def loop_ended() -> bool:
    for thread in threading.enumerate():
        if thread.name == LOOP:
            thread.join(10)
            return not thread.is_alive()
    return True


def overdue_task(tmp_path: Path) -> None:
    database(tmp_path).parent.mkdir(mode=0o700, exist_ok=True)
    with Store(database(tmp_path)) as opened:
        core.create_task(
            opened,
            title="Synthetic service task",
            source="owner",
            deadline=Deadline(OVERDUE, "UTC", True),
        )


@pytest.mark.xfail(reason=MARK_4B, strict=True)
def test_without_a_notifier_the_loop_queues_beside_the_api(
    ready: None, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from docket import service
    from docket.store import LoopStatus

    overdue_task(tmp_path)
    served = []

    def serve(app, port) -> None:
        first_pass(tmp_path)
        served.append((port, loop_alive()))

    monkeypatch.setattr(server, "run_app", serve)
    said = []
    service.run_service(get_settings(), notifier=None, say=said.append)
    assert served == [(8767, True)]
    assert said == [
        "Serving on http://127.0.0.1:8767",
        "MCP is not served: run docket clients add hermes.",
        "Reminders are queued for Hermes to claim.",
    ]
    assert not loop_alive()
    with Store(database(tmp_path)) as opened:
        assert opened.loop_status() == LoopStatus(
            pass_at=T0,
            sent=1,
            digest=True,
            reminders_failures=0,
            digest_failures=0,
            skipped=(),
        )


@pytest.mark.parametrize(
    ("setting", "digest"),
    [("09:15", True), ("17:00", False), (None, True)],
    ids=["slot-passed", "slot-ahead", "default-seven"],
)
def test_with_a_notifier_the_loop_runs_beside_the_api(
    ready: None,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    setting: str | None,
    digest: bool,
) -> None:
    from docket import service
    from docket.store import LoopStatus

    if setting is not None:
        monkeypatch.setenv("DOCKET_DIGEST_TIME", setting)
    overdue_task(tmp_path)
    served = []

    def serve(app, port) -> None:
        first_pass(tmp_path)
        served.append((port, loop_alive()))

    monkeypatch.setattr(server, "run_app", serve)
    said = []
    notifier = FakeNotifier()
    service.run_service(get_settings(), notifier=notifier, say=said.append)
    assert served == [(8767, True)]
    assert said == [
        "Serving on http://127.0.0.1:8767",
        "MCP is not served: run docket clients add hermes.",
    ]
    assert not loop_alive()
    with Store(database(tmp_path)) as opened:
        assert opened.loop_status() == LoopStatus(
            pass_at=T0,
            sent=1,
            digest=digest,
            reminders_failures=0,
            digest_failures=0,
            skipped=(),
        )
    assert [type(sent).__name__ for sent in notifier.delivered] == ["Notice"] + (
        ["Digest"] if digest else []
    )


def test_the_loop_opens_its_own_store_in_its_own_thread(
    ready: None, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from docket import service

    opened_in = []
    real = store.open_store

    def open_store(settings):
        opened_in.append(threading.current_thread().name)
        return real(settings)

    monkeypatch.setattr(store, "open_store", open_store)
    monkeypatch.setattr(server, "run_app", lambda app, port: first_pass(tmp_path))
    service.run_service(get_settings(), notifier=FakeNotifier(), say=lambda line: None)
    assert sorted(opened_in) == [LOOP, PRUNES]


def test_a_loop_that_cannot_start_leaves_the_api_serving_and_says_nothing(
    ready: None,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    from docket import service

    def broken(settings):
        raise StoreError("store startup unavailable")

    monkeypatch.setattr(store, "open_store", broken)
    escaped = []
    monkeypatch.setattr(threading, "excepthook", lambda args: escaped.append(args.exc_type))
    served = []
    monkeypatch.setattr(server, "run_app", lambda app, port: served.append(loop_ended()))
    service.run_service(get_settings(), notifier=FakeNotifier(), say=lambda line: None)
    assert (served, escaped) == ([True], [])
    assert capsys.readouterr() == ("", "")
    with Store(database(tmp_path)) as opened:
        assert opened.loop_status() is None


@pytest.mark.parametrize("stop", [signal.SIGTERM, signal.SIGINT], ids=["sigterm", "sigint"])
def test_a_stop_signal_ends_the_loop_and_the_handlers_are_restored(
    ready: None, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, stop: signal.Signals
) -> None:
    from docket import service

    before = {sig: signal.getsignal(sig) for sig in (signal.SIGTERM, signal.SIGINT)}
    ended = []

    def serve(app, port) -> None:
        first_pass(tmp_path)
        installed = signal.getsignal(stop)
        # Never raise the signal into the test process unless the service has caught it.
        assert callable(installed) and installed is not before[stop]
        signal.raise_signal(stop)
        ended.append(loop_ended())

    monkeypatch.setattr(server, "run_app", serve)
    service.run_service(get_settings(), notifier=FakeNotifier(), say=lambda line: None)
    assert ended == [True]
    assert {sig: signal.getsignal(sig) for sig in before} == before


def test_an_api_that_fails_still_stops_the_loop(
    ready: None, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from docket import service

    before = {sig: signal.getsignal(sig) for sig in (signal.SIGTERM, signal.SIGINT)}

    def serve(app, port) -> None:
        first_pass(tmp_path)
        raise SyntheticBug()

    monkeypatch.setattr(server, "run_app", serve)
    with pytest.raises(SyntheticBug):
        service.run_service(get_settings(), notifier=FakeNotifier(), say=lambda line: None)
    assert not loop_alive()
    assert {sig: signal.getsignal(sig) for sig in before} == before


@pytest.mark.parametrize(
    ("setup", "error", "message"),
    [
        ("no-zone", ConfigError, "DOCKET_TIME_ZONE is not set"),
        ("no-clients", ServeError, "No clients yet: run docket clients add email."),
    ],
    ids=["no-zone", "no-clients"],
)
def test_a_service_that_cannot_start_serves_nothing(
    ready: None,
    monkeypatch: pytest.MonkeyPatch,
    fake_keychain: FakeKeychain,
    tmp_path: Path,
    setup: str,
    error: type[Exception],
    message: str,
) -> None:
    from docket import service

    if setup == "no-zone":
        monkeypatch.delenv("DOCKET_TIME_ZONE")
    else:
        fake_keychain.secrets.clear()
    before = {sig: signal.getsignal(sig) for sig in (signal.SIGTERM, signal.SIGINT)}
    served, said = [], []
    monkeypatch.setattr(server, "run_app", lambda app, port: served.append(port))
    with pytest.raises(error) as raised:
        service.run_service(get_settings(), notifier=FakeNotifier(), say=said.append)
    assert str(raised.value) == message
    assert (served, said, loop_alive()) == ([], [], False)
    assert {sig: signal.getsignal(sig) for sig in before} == before
