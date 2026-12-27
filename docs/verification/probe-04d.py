"""Synthetic snooze properties: `docket run`, started as a real process with real uvicorn on
127.0.0.1 and no notifier, holds two tasks whose deadlines are two hours away; Hermes snoozes one
by minutes and the other until an instant, over MCP. Each snooze voids only the reminders that
would have fired before the instant, plans exactly one in their place, keeps every later reminder,
moves no deadline and writes no audit row; a repeat with the same request_key changes nothing; bad
arguments are refused by code; and a snooze without the Hermes token is refused and changes
nothing.

The child creates both tasks through its own store **before** it starts the service, as
probe-04b.py and probe-04c.py do. Their deadlines are in the future on purpose: the loop's first
pass then has nothing due, so it queues nothing and the only thing that moves a reminder in this
probe is the snooze. The child prints the deadline it used, so every expected instant here is
computed from it rather than from the wall clock.

The `until` check names an exact minute, so its one new reminder is compared instant for instant
with no tolerance; the `minutes` check compares against a two-minute window, because only the
child knows the moment it was called.

It uses temporary folders, an in-memory keychain in each child and 127.0.0.1 only; no real
Keychain, Hermes or data. Run from the repository root:
.venv/bin/python docs/verification/probe-04d.py
"""

import http.client
import json
import os
import signal
import socket
import sqlite3
import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
WAIT = 20.0
MCP_PATH = "/mcp"
QUEUEING = "Reminders are queued for Hermes to claim."
ACCEPT = "application/json, text/event-stream"
TITLES = ("Synthetic probe snooze", "Synthetic probe quiet")
# The plan a two-hour deadline gets, as (kind, minutes from the deadline): one hour before, the
# deadline itself, then the seven late reminders of reminder_plan.LATE_MINUTES.
PLAN = (
    ("before", -60),
    ("due", 0),
    ("late", 30),
    ("late", 60),
    ("late", 120),
    ("late", 180),
    ("late", 240),
    ("late", 480),
    ("late", 720),
)
# Runs in its own process under one source tree. An in-memory keychain replaces the real one
# before any docket import; the tokens and the deadline are the first line out. Both tasks share
# one deadline two hours ahead, so neither has anything due and the first pass queues nothing.
CHILD = r"""
import json, sys
from datetime import timedelta
sys.path[:0] = [sys.argv[1]]
import keyring.core
from keyring.backend import KeyringBackend
from keyring.errors import KeyringError

class Keychain(KeyringBackend):
    priority = 0
    secrets = {}
    def get_password(self, service, username):
        return self.secrets.get((service, username))
    def set_password(self, service, username, password):
        self.secrets[(service, username)] = password
    def delete_password(self, service, username):
        raise KeyringError("probe never deletes")

keyring.core._keyring_backend = Keychain()
from docket.clients import issue_token
answer = {"email": issue_token("email"), "hermes": issue_token("hermes")}
from docket import clock, core
from docket.config import get_settings
from docket.deadlines import Deadline
from docket.store import open_store
with open_store(get_settings()) as store:
    deadline = Deadline(clock.now() + timedelta(hours=2), "UTC", True)
    for title in ("Synthetic probe snooze", "Synthetic probe quiet"):
        core.create_task(store, title=title, source="owner", deadline=deadline)
answer["deadline"] = deadline.at.isoformat()
print(json.dumps(answer), flush=True)
from docket.cli import app
app(["run"], prog_name="docket")
"""


def oracle() -> None:
    assert first_data('event: message\ndata: {"id": 1}\n\n') == {"id": 1}
    assert first_data("not an event stream") is None
    assert coded({"isError": True, "content": [{"text": "... tool x: invalid_snooze"}]}) == (
        "invalid_snooze"
    )
    assert coded({"structuredContent": {}}) is None
    moment = datetime.fromisoformat("2026-11-20T18:17:43.500000+00:00")
    assert minute_of(moment) == {"date": "2026-11-20", "time": "18:17", "time_zone": "UTC"}
    assert within(moment, moment - timedelta(seconds=30), timedelta(minutes=2)) is True
    assert within(moment, moment - timedelta(minutes=5), timedelta(minutes=2)) is False


def first_data(text: str):
    """The first JSON object of an SSE body, or of a plain JSON body."""
    for line in text.splitlines():
        if line.startswith("data:"):
            return json.loads(line[len("data:") :].strip())
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return None


def coded(result: dict):
    """The refusal code a failed tool result ends with, or None when it did not fail."""
    if not result.get("isError"):
        return None
    texts = [part.get("text", "") for part in result.get("content", [])]
    return texts[0].rsplit(": ", 1)[-1].strip() if texts else ""


def minute_of(moment: datetime) -> dict:
    """That instant's minute as an `until` value in UTC, which is the child's home zone."""
    return {
        "date": moment.date().isoformat(),
        "time": moment.strftime("%H:%M"),
        "time_zone": "UTC",
    }


def within(found: datetime, earliest: datetime, span: timedelta) -> bool:
    return earliest <= found <= earliest + span


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


class Child:
    def __init__(self, folder: Path) -> None:
        self.web, self.mcp = free_port(), free_port()
        env = {
            "PATH": os.environ.get("PATH", ""),
            "HOME": str(folder / "home"),
            "DOCKET_DATA_DIR": str(folder / "data"),
            "DOCKET_TIME_ZONE": "UTC",
            "DOCKET_DIGEST_TIME": "00:00",
            "DOCKET_WEB_PORT": str(self.web),
            "DOCKET_MCP_PORT": str(self.mcp),
        }
        self.database = folder / "data" / "docket.sqlite3"
        self.process = subprocess.Popen(
            [sys.executable, "-I", "-c", CHILD, str(ROOT / "src")],
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        first = self.process.stdout.readline()
        if not first:
            self.fail("stopped before it issued a token")
        self.tokens = json.loads(first)
        self.deadline = datetime.fromisoformat(self.tokens["deadline"])
        self.lines = [first.strip()]

    def fail(self, what: str) -> None:
        self.process.kill()
        _, err = self.process.communicate()
        last = [line for line in err.splitlines() if line.strip(" ─│╭╮╰╯")] or ["no output"]
        raise AssertionError(f"the child {what}: {last[-1].strip(' │')}")

    def ask(self, port: int, path: str, body: dict, headers: dict) -> tuple:
        connection = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        try:
            connection.request("POST", path, body=json.dumps(body), headers=headers)
            answer = connection.getresponse()
            text = answer.read().decode("utf-8", "replace")
            return answer.status, dict(answer.getheaders()), text
        finally:
            connection.close()

    def attempt(self, name: str, arguments: dict, token: str | None = None) -> tuple:
        """Call one tool and return (status, raw body, the JSON-RPC result or None)."""
        body = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": name, "arguments": arguments},
        }
        headers = {"Content-Type": "application/json", "Accept": ACCEPT}
        given = self.tokens["hermes"] if token is None else token
        if given:
            headers["Authorization"] = f"Bearer {given}"
        status, _, text = self.ask(self.mcp, MCP_PATH, body, headers)
        answered = first_data(text)
        result = answered.get("result") if isinstance(answered, dict) else None
        return status, text, result

    def tool(self, name: str, arguments: dict) -> dict:
        """Call one tool as Hermes and require a structured answer."""
        status, text, result = self.attempt(name, arguments)
        if status != 200 or not isinstance(result, dict):
            raise AssertionError(f"{name} answered {status} {text.strip()[:160]!r}")
        if result.get("isError"):
            raise AssertionError(f"{name} answered an error: {json.dumps(result)[:160]}")
        structured = result.get("structuredContent")
        if not isinstance(structured, dict):
            raise AssertionError(f"{name} carried no structured content: {json.dumps(result)[:160]}")
        return structured

    def refused(self, name: str, arguments: dict) -> str:
        """Call one tool as Hermes and require a refusal; answer its code."""
        status, text, result = self.attempt(name, arguments)
        if status != 200 or not isinstance(result, dict):
            raise AssertionError(f"{name} answered {status} {text.strip()[:160]!r}")
        code = coded(result)
        if code is None:
            raise AssertionError(f"{name} was answered, not refused: {json.dumps(result)[:160]}")
        return code

    def rows(self, sql: str) -> list:
        with sqlite3.connect(self.database) as db:
            return db.execute(sql).fetchall()

    def reminders(self, task: int) -> list:
        """One task's reminder rows, oldest row first, as (kind, fire_at, voided)."""
        found = self.rows(
            "SELECT kind, fire_at, voided_at FROM reminders "
            f"WHERE task = {int(task)} ORDER BY number"
        )
        return [(kind, datetime.fromisoformat(fire), voided) for kind, fire, voided in found]

    def actions(self) -> list:
        """Every audit action in the store, for both tasks: one `create` each and nothing more."""
        return sorted(action for (action,) in self.rows("SELECT action FROM audit_log"))

    def serving(self, port: int) -> None:
        until = time.monotonic() + WAIT
        while time.monotonic() < until:
            if self.process.poll() is not None:
                self.fail(f"stopped before it served port {port}")
            try:
                socket.create_connection(("127.0.0.1", port), timeout=1).close()
                return
            except OSError:
                time.sleep(0.05)
        self.fail(f"served nothing on port {port} within {WAIT:.0f} seconds")

    def stop(self, sig: signal.Signals) -> tuple[int, list, str]:
        self.process.send_signal(sig)
        try:
            out, err = self.process.communicate(timeout=WAIT)
        except subprocess.TimeoutExpired:
            self.fail(f"was still running {WAIT:.0f} seconds after {sig.name}")
        return self.process.returncode, self.lines + out.splitlines(), err


def stopped_cleanly(sig: signal.Signals, code: int, err: str) -> None:
    if code != 0:
        raise AssertionError(f"after {sig.name} the process exited {code}, not 0")
    if err:
        raise AssertionError(f"after {sig.name} stderr was not empty: {err.splitlines()[-1]}")


def started(root: Path) -> Child:
    child = Child(root)
    child.serving(child.web)
    child.serving(child.mcp)
    return child


def planned(child: Child) -> list:
    """The nine rows a two-hour deadline is planned with, as this child stored them."""
    return [(kind, child.deadline + timedelta(minutes=offset), None) for kind, offset in PLAN]


def quiet_by_minutes(root: Path) -> None:
    child = started(root)
    if child.reminders(1) != planned(child):
        raise AssertionError(f"the planted plan read back as {child.reminders(1)}")

    before = child.tool("get_task", {"id": "t1"})
    answered = child.tool(
        "snooze_task",
        {"id": "t1", "minutes": 90, "request_key": "probe-4d:step-1"},
    )
    if answered.get("changed") is not True:
        raise AssertionError(f"the snooze answered {json.dumps(answered)[:200]}")
    for field in ("deadline", "work", "state", "updated_at", "title"):
        if answered.get(field) != before.get(field):
            raise AssertionError(f"the snooze changed {field}: {answered.get(field)!r}")

    rows = child.reminders(1)
    if len(rows) != 10:
        raise AssertionError(f"the snooze left {len(rows)} reminder rows, not 10")
    voided = [row for row in rows if row[2] is not None]
    if [(kind, fire) for kind, fire, _ in voided] != [planned(child)[0][:2]]:
        raise AssertionError(f"the snooze voided {[(k, str(f)) for k, f, _ in voided]}")
    if rows[1:9] != planned(child)[1:]:
        raise AssertionError("the snooze disturbed a reminder it should have left alone")
    kind, fire, still = rows[9]
    # The call happened between the child's create and now, so the one new reminder sits 90
    # minutes after a moment inside that window: never earlier than the deadline minus 30.
    if (kind, still) != ("before", None) or not within(
        fire, child.deadline - timedelta(minutes=30), timedelta(minutes=2)
    ):
        raise AssertionError(f"the planted replacement is {kind} at {fire}, not a before at -30")

    again = child.tool(
        "snooze_task",
        {"id": "t1", "minutes": 90, "request_key": "probe-4d:step-1"},
    )
    if again != answered | {"changed": False}:
        raise AssertionError(f"the repeat answered {json.dumps(again)[:200]}")
    if child.reminders(1) != rows:
        raise AssertionError("the repeat moved a reminder")
    if child.actions() != ["create", "create"]:
        raise AssertionError(f"the snooze wrote audit rows {child.actions()}")

    shown = child.tool("get_task", {"id": "t1"})
    if len(shown.get("reminders", [])) != 9 or shown.get("deadline") != before.get("deadline"):
        raise AssertionError(f"get_task shows {json.dumps(shown)[:200]}")

    code, lines, err = child.stop(signal.SIGTERM)
    stopped_cleanly(signal.SIGTERM, code, err)
    expected = [
        f"Serving on http://127.0.0.1:{child.web}",
        f"MCP on http://127.0.0.1:{child.mcp}{MCP_PATH}",
        QUEUEING,
    ]
    if lines[1:] != expected:
        raise AssertionError(f"docket run said {lines[1:]}, not {expected}")


def quiet_until_an_instant(root: Path) -> None:
    child = started(root)
    target = (child.deadline + timedelta(hours=1)).replace(second=0, microsecond=0)
    answered = child.tool(
        "snooze_task",
        {"id": "t2", "until": minute_of(target), "request_key": "probe-4d:step-2"},
    )
    if answered.get("changed") is not True:
        raise AssertionError(f"the snooze answered {json.dumps(answered)[:200]}")

    rows = child.reminders(2)
    voided = [(kind, fire) for kind, fire, mark in rows if mark is not None]
    # The target is the minute of the deadline plus an hour, so it lands on or just before the
    # late reminder at +60: that one is never earlier than the target, so three rows are voided.
    if voided != [(kind, fire) for kind, fire, _ in planned(child)[:3]]:
        raise AssertionError(f"it voided {[(k, str(f)) for k, f in voided]}, not the first three")
    if rows[9] != ("late", target, None):
        raise AssertionError(f"the one new reminder is {rows[9]}, not a late at {target}")
    if child.reminders(1) != planned(child):
        raise AssertionError("snoozing t2 moved t1's reminders")

    refusals = {
        "both": {
            "id": "t2",
            "minutes": 60,
            "until": minute_of(target),
            "request_key": "probe-4d:other",
        },
        "neither": {"id": "t2", "request_key": "probe-4d:other"},
        "too-short": {"id": "t2", "minutes": 4, "request_key": "probe-4d:other"},
        "beyond-every-id": {"id": "t99", "minutes": 60, "request_key": "probe-4d:other"},
        "other-delay": {"id": "t2", "minutes": 120, "request_key": "probe-4d:step-2"},
    }
    expected = {
        "both": "invalid_snooze",
        "neither": "invalid_snooze",
        "too-short": "invalid_snooze",
        "beyond-every-id": "unknown_task",
        "other-delay": "key_reused",
    }
    found = {name: child.refused("snooze_task", body) for name, body in refusals.items()}
    if found != expected:
        raise AssertionError(f"the refusals were {found}, not {expected}")
    if child.reminders(2) != rows:
        raise AssertionError("a refused snooze moved a reminder")

    code, lines, err = child.stop(signal.SIGINT)
    stopped_cleanly(signal.SIGINT, code, err)
    if lines[-1] != QUEUEING:
        raise AssertionError(f"docket run said {lines[1:]}, whose last line is not {QUEUEING!r}")


def no_token(root: Path) -> None:
    child = started(root)
    for token in ("synthetic-wrong-token-4d", ""):
        arguments = {"id": "t1", "minutes": 90, "request_key": "probe-4d:unauthorised"}
        status, text, _ = child.attempt("snooze_task", arguments, token=token)
        if status != 401:
            raise AssertionError(f"snooze with {token!r} answered {status}, not 401: {text[:160]}")
    if child.reminders(1) != planned(child) or child.reminders(2) != planned(child):
        raise AssertionError("a refused snooze changed a reminder")
    if child.rows("SELECT key FROM request_keys"):
        raise AssertionError("a refused snooze stored a request key")
    code, lines, err = child.stop(signal.SIGTERM)
    stopped_cleanly(signal.SIGTERM, code, err)
    if lines[-1] != QUEUEING:
        raise AssertionError(f"docket run said {lines[1:]}, whose last line is not {QUEUEING!r}")


def main() -> None:
    oracle()
    print("oracle ok")
    if "--oracle-only" in sys.argv:
        print("FAILURES 0")
        return
    failures = 0
    checks = (
        ("a snooze by minutes", quiet_by_minutes, "one replacement, the rest kept, no audit row"),
        ("a snooze until an instant", quiet_until_an_instant, "one replacement at that minute"),
        ("a snooze without the token", no_token, "401 and nothing moved"),
    )
    for name, check, expected in checks:
        with TemporaryDirectory() as directory:
            try:
                check(Path(directory))
            except Exception as raised:
                detail = str(raised) if isinstance(raised, AssertionError) else ""
                print(
                    f"FAIL {name}: expected {expected}; "
                    f"{detail or type(raised).__name__ + ' ' + str(raised)}"
                )
                failures += 1
            else:
                print(name + " ok")
    print(f"FAILURES {failures}")


if __name__ == "__main__":
    main()
