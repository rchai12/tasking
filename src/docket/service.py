"""The Stage 5 service: the intake API, and the reminder loop once a notifier exists."""

import signal
import threading
from collections.abc import Callable

import uvicorn

from docket import clients, config, mcp_http, pruning, reminders, server, store
from docket.config import Settings
from docket.notifier import Notifier

LOOP_THREAD = "docket-loop"
PRUNE_THREAD = "docket-prune"
MCP_THREAD = "docket-mcp"
NO_NOTIFIER_LINE = "Reminders are not sent until Discord is connected."
NO_MCP_LINE = "MCP is not served: run docket clients add hermes."


def run_service(
    settings: Settings, *, notifier: Notifier | None, say: Callable[[str], None]
) -> None:
    zone = config.home_zone(settings)
    app = server.build_app(settings)
    token = clients.mcp_token()
    mcp_app = None if token is None else mcp_http.build_mcp_app(settings, token)
    stop = threading.Event()
    previous = {
        signal.SIGTERM: signal.getsignal(signal.SIGTERM),
        signal.SIGINT: signal.getsignal(signal.SIGINT),
    }

    def handle(signum: int, frame: object) -> None:
        stop.set()

    thread: threading.Thread | None = None
    mcp_thread: threading.Thread | None = None
    listener: uvicorn.Server | None = None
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
        if mcp_app is None:
            say(NO_MCP_LINE)
        else:
            say(f"MCP on http://127.0.0.1:{settings.mcp_port}{mcp_http.MCP_PATH}")
            listener = mcp_http.make_listener(mcp_app, settings.mcp_port)
            mcp_thread = threading.Thread(target=listener.run, name=MCP_THREAD)
            mcp_thread.start()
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
        if listener is not None:
            listener.should_exit = True
        if mcp_thread is not None:
            mcp_thread.join()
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
