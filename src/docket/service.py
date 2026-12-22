"""The Stage 5 service: the intake API, and the reminder loop once a notifier exists."""

import signal
import threading
from collections.abc import Callable

from docket import config, pruning, reminders, server, store
from docket.config import Settings
from docket.notifier import Notifier

LOOP_THREAD = "docket-loop"
PRUNE_THREAD = "docket-prune"
NO_NOTIFIER_LINE = "Reminders are not sent until Discord is connected."


def run_service(
    settings: Settings, *, notifier: Notifier | None, say: Callable[[str], None]
) -> None:
    zone = config.home_zone(settings)
    app = server.build_app(settings)
    stop = threading.Event()
    previous = {
        signal.SIGTERM: signal.getsignal(signal.SIGTERM),
        signal.SIGINT: signal.getsignal(signal.SIGINT),
    }

    def handle(signum: int, frame: object) -> None:
        stop.set()

    thread: threading.Thread | None = None
    prune_thread = threading.Thread(
        target=_prunes,
        args=(settings, zone, stop),
        name=PRUNE_THREAD,
    )
    try:
        signal.signal(signal.SIGTERM, handle)
        signal.signal(signal.SIGINT, handle)
        prune_thread.start()
        say(f"Serving on http://127.0.0.1:{settings.web_port}")
        if notifier is None:
            say(NO_NOTIFIER_LINE)
        else:
            thread = threading.Thread(
                target=_loop,
                args=(settings, notifier, zone, stop),
                name=LOOP_THREAD,
            )
            thread.start()
        server.run_app(app, settings.web_port)
    finally:
        stop.set()
        if thread is not None:
            thread.join()
        prune_thread.join()
        signal.signal(signal.SIGTERM, previous[signal.SIGTERM])
        signal.signal(signal.SIGINT, previous[signal.SIGINT])


def _loop(settings: Settings, notifier: Notifier, zone: str, stop: threading.Event) -> None:
    try:
        with store.open_store(settings) as opened:
            reminders.run_loop(
                opened,
                notifier,
                zone=zone,
                at=settings.digest_time,
                stop=stop,
            )
    except Exception:
        return


def _prunes(settings: Settings, zone: str, stop: threading.Event) -> None:
    try:
        with store.open_store(settings) as opened:
            pruning.run_prunes(opened, zone=zone, stop=stop)
    except Exception:
        return
