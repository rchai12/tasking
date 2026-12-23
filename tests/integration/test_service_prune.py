"""Phase 5i: `docket run` prunes in its own thread, whether or not a notifier exists."""

import signal
import threading
import time as timing
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from docket import clock, server, store
from docket.clients import issue_token
from docket.config import get_settings
from docket.store import Store, StoreError
from tests.fakes import FakeKeychain
from tests.notifier_cases import SyntheticBug

MARK = "Phase 5i given test: remove this marker"
MARK_4B = "Phase 4b given test: remove this marker"
T0 = datetime(2026, 12, 22, 16, tzinfo=UTC)
OLD = datetime(2025, 12, 22, 16, tzinfo=UTC) - timedelta(seconds=1)
PRUNES = "docket-prune"
LOOP = "docket-loop"
GMAIL = {"provider": "gmail", "message_id": "synthetic-id", "link": "https://mail.example/1"}


@pytest.fixture
def ready(monkeypatch: pytest.MonkeyPatch, fake_keychain: FakeKeychain) -> None:
    monkeypatch.setenv("DOCKET_TIME_ZONE", "UTC")
    monkeypatch.setattr(clock, "now", lambda: T0)
    issue_token("email")


def database(tmp_path: Path) -> Path:
    return tmp_path / "data" / "docket.sqlite3"


def prune_alive() -> bool:
    return any(thread.name == PRUNES for thread in threading.enumerate())


def prune_ended() -> bool:
    for thread in threading.enumerate():
        if thread.name == PRUNES:
            thread.join(10)
            return not thread.is_alive()
    return True


def first_prune(tmp_path: Path) -> None:
    """Wait, as a server would serve meanwhile, until the job has recorded one run."""
    deadline = timing.monotonic() + 10
    while timing.monotonic() < deadline:
        if database(tmp_path).exists():
            with Store(database(tmp_path)) as opened:
                if opened.prune_run(T0.date()) is not None:
                    return
        timing.sleep(0.01)
    raise AssertionError("the prune job recorded no run within 10 seconds")


def old_task(tmp_path: Path) -> str:
    """One task ended long ago, with one link and one retry key to prune."""
    database(tmp_path).parent.mkdir(mode=0o700, exist_ok=True)
    with Store(database(tmp_path)) as opened:
        with opened.transaction():
            task = opened.insert_task(
                title="Synthetic ended task",
                state="done",
                deadline=None,
                work=None,
                source="owner",
                provider=None,
                message_id=None,
                link=None,
                at=OLD,
            )
            link = opened.insert_link(task.id, at=OLD, **GMAIL)
            opened.insert_request_key(
                client="email",
                key="k1",
                request={},
                task_id=task.id,
                link_id=link.id,
                at=OLD,
            )
        return task.id


@pytest.mark.xfail(reason=MARK_4B, strict=True)
def test_the_prune_job_runs_without_a_notifier(
    ready: None, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from docket import service

    served = []

    def serve(app, port) -> None:
        first_prune(tmp_path)
        served.append((port, prune_alive()))

    monkeypatch.setattr(server, "run_app", serve)
    said = []
    service.run_service(get_settings(), notifier=None, say=said.append)
    assert served == [(8767, True)]
    assert said == [
        "Serving on http://127.0.0.1:8767",
        "MCP is not served: run docket clients add hermes.",
        "Reminders are queued for Hermes to claim.",
    ]
    assert not prune_alive()


def test_the_prune_job_removes_what_is_past_its_year(
    ready: None, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from docket import service
    from docket.store import PruneRun

    task_id = old_task(tmp_path)
    monkeypatch.setattr(server, "run_app", lambda app, port: first_prune(tmp_path))
    service.run_service(get_settings(), notifier=None, say=lambda line: None)
    with Store(database(tmp_path)) as opened:
        assert opened.links(task_id) == []
        assert opened.request_key("email", "k1") is None
        assert opened.task(task_id) is not None
        assert opened.prune_run(T0.date()) == PruneRun(day=T0.date(), at=T0, links=1, keys=1)


@pytest.mark.xfail(reason=MARK_4B, strict=True)
def test_the_prune_job_opens_its_own_store_in_its_own_thread(
    ready: None, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from docket import service

    opened_in = []
    real = store.open_store

    def open_store(settings):
        opened_in.append(threading.current_thread().name)
        return real(settings)

    monkeypatch.setattr(store, "open_store", open_store)
    monkeypatch.setattr(server, "run_app", lambda app, port: first_prune(tmp_path))
    service.run_service(get_settings(), notifier=None, say=lambda line: None)
    # With no notifier the loop thread runs too and opens its own store; `run_service` joins it
    # before it returns, so both opens have happened by now, each exactly once.
    assert sorted(opened_in) == [LOOP, PRUNES]


def test_a_prune_job_that_cannot_start_leaves_the_api_serving_and_says_nothing(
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
    monkeypatch.setattr(server, "run_app", lambda app, port: served.append(prune_ended()))
    service.run_service(get_settings(), notifier=None, say=lambda line: None)
    assert (served, escaped) == ([True], [])
    assert capsys.readouterr() == ("", "")


@pytest.mark.parametrize("stop", [signal.SIGTERM, signal.SIGINT], ids=["sigterm", "sigint"])
def test_a_stop_signal_ends_the_prune_job_and_the_handlers_are_restored(
    ready: None, monkeypatch: pytest.MonkeyPatch, tmp_path: Path, stop: signal.Signals
) -> None:
    from docket import service

    before = {sig: signal.getsignal(sig) for sig in (signal.SIGTERM, signal.SIGINT)}
    ended = []

    def serve(app, port) -> None:
        first_prune(tmp_path)
        installed = signal.getsignal(stop)
        # Never raise the signal into the test process unless the service has caught it.
        assert callable(installed) and installed is not before[stop]
        signal.raise_signal(stop)
        ended.append(prune_ended())

    monkeypatch.setattr(server, "run_app", serve)
    service.run_service(get_settings(), notifier=None, say=lambda line: None)
    assert ended == [True]
    assert {sig: signal.getsignal(sig) for sig in before} == before


def test_an_api_that_fails_still_stops_the_prune_job(
    ready: None, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    from docket import service

    def serve(app, port) -> None:
        first_prune(tmp_path)
        raise SyntheticBug()

    monkeypatch.setattr(server, "run_app", serve)
    with pytest.raises(SyntheticBug):
        service.run_service(get_settings(), notifier=None, say=lambda line: None)
    assert not prune_alive()
