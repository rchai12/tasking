"""Synthetic service properties: `docket run`, started as a real process with real uvicorn on
127.0.0.1, serves intake while the reminder loop runs beside it; SIGTERM or SIGINT stops both
parts and the process exits 0 with nothing on stderr; a restart on the same data folder sends no
notice or digest twice; with no notifier the loop never runs.

It uses temporary folders, an in-memory keychain in each child and 127.0.0.1 only; no real
Keychain, Discord or data. Run from the repository root:
.venv/bin/python docs/verification/probe-05g.py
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
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
WAIT = 15.0
WAITING = "Reminders are not sent until Discord is connected."
BODY = {
    "source": "email",
    "title": "Synthetic probe intake",
    "deadline": None,
    "provider": "gmail",
    "message_id": "probe/1",
    "link": "https://mail.example/probe/1",
}
# Runs in its own process under one source tree. An in-memory keychain replaces the real one
# before any docket import; the client token is the first line out. In "loop" mode an overdue
# task is created and the service runs with a notifier that prints each delivery; in "cli" mode
# `docket run` itself runs, with no notifier.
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
print(json.dumps(issue_token("email")), flush=True)
if sys.argv[2] == "cli":
    from docket.cli import app
    app(["run"], prog_name="docket")
from docket import clock, core, service
from docket.config import get_settings
from docket.deadlines import Deadline
from docket.store import open_store

class Notifier:
    def send(self, notice):
        print(json.dumps(["notice", notice.key, notice.task_id]), flush=True)
    def send_digest(self, digest):
        print(json.dumps(["digest", digest.key, [line.task_id for line in digest.lines]]),
              flush=True)

settings = get_settings()
if sys.argv[3] == "first":
    with open_store(settings) as store:
        core.create_task(store, title="Synthetic overdue task", source="owner",
                         deadline=Deadline(clock.now() - timedelta(hours=60), "UTC", True))
service.run_service(settings, notifier=Notifier(), say=print)
print(json.dumps(["returned"]), flush=True)
"""


def oracle() -> None:
    lines = ['"token"', "Serving on http://127.0.0.1:1", '["notice", "k1", "t1"]', '["returned"]']
    assert deliveries(lines) == [["notice", "k1", "t1"]]
    assert repeated([["notice", "k1", "t1"], ["digest", "k2", ["t1"]]]) == []
    assert repeated([["notice", "k1", "t1"], ["notice", "k1", "t1"]]) == ["k1"]


def deliveries(lines: list[str]) -> list[list]:
    found = []
    for line in lines[1:]:
        if line.startswith("["):
            entry = json.loads(line)
            if entry[0] in ("notice", "digest"):
                found.append(entry)
    return found


def repeated(entries: list[list]) -> list[str]:
    keys = [entry[1] for entry in entries]
    return sorted({key for key in keys if keys.count(key) > 1})


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


class Child:
    def __init__(self, folder: Path, port: int, mode: str, run: str) -> None:
        env = {
            "PATH": os.environ.get("PATH", ""),
            "HOME": str(folder / "home"),
            "DOCKET_DATA_DIR": str(folder / "data"),
            "DOCKET_TIME_ZONE": "UTC",
            "DOCKET_DIGEST_TIME": "00:00",
            "DOCKET_WEB_PORT": str(port),
        }
        self.port = port
        self.database = folder / "data" / "docket.sqlite3"
        self.process = subprocess.Popen(
            [sys.executable, "-I", "-c", CHILD, str(ROOT / "src"), mode, run],
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        first = self.process.stdout.readline()
        if not first:
            self.fail("stopped before it issued a token")
        self.token = json.loads(first)
        self.lines = [first.strip()]

    def fail(self, what: str) -> None:
        self.process.kill()
        _, err = self.process.communicate()
        last = [line for line in err.splitlines() if line.strip(" ─│╭╮╰╯")] or ["no output"]
        raise AssertionError(f"the child {what}: {last[-1].strip(' │')}")

    def post(self, key: str) -> tuple[int, str]:
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        try:
            connection.request(
                "POST",
                "/tasks",
                body=json.dumps(BODY),
                headers={
                    "Authorization": f"Bearer {self.token}",
                    "Idempotency-Key": key,
                    "Content-Type": "application/json",
                },
            )
            answer = connection.getresponse()
            return answer.status, json.loads(answer.read())["id"]
        finally:
            connection.close()

    def serving(self) -> None:
        until = time.monotonic() + WAIT
        while time.monotonic() < until:
            if self.process.poll() is not None:
                self.fail("stopped before it served")
            try:
                socket.create_connection(("127.0.0.1", self.port), timeout=1).close()
                return
            except OSError:
                time.sleep(0.05)
        self.fail(f"served nothing within {WAIT:.0f} seconds")

    def passes(self) -> list:
        if not self.database.exists():
            return []
        with sqlite3.connect(self.database) as db:
            return db.execute("SELECT pass_at FROM loop_status").fetchall()

    def recorded(self, after: object = None) -> None:
        until = time.monotonic() + WAIT
        while time.monotonic() < until:
            found = self.passes()
            if found and found[0][0] != after:
                return
            time.sleep(0.05)
        self.fail(f"recorded no new loop pass within {WAIT:.0f} seconds")

    def stop(self, sig: signal.Signals) -> tuple[int, list[str], str]:
        self.process.send_signal(sig)
        try:
            out, err = self.process.communicate(timeout=WAIT)
        except subprocess.TimeoutExpired:
            self.fail(f"was still running {WAIT:.0f} seconds after {sig.name}")
        return self.process.returncode, self.lines + out.splitlines(), err


def stopped_cleanly(sig: signal.Signals, code: int, lines: list[str], err: str, end: str) -> None:
    if code != 0:
        raise AssertionError(f"after {sig.name} the process exited {code}, not 0")
    if err:
        raise AssertionError(f"after {sig.name} stderr was not empty: {err.splitlines()[-1]}")
    if lines[-1] != end:
        raise AssertionError(f"after {sig.name} the last line was {lines[-1]!r}, not {end!r}")


def intake(child: Child) -> None:
    first, second = child.post("probe:1"), child.post("probe:1")
    if (first[0], second[0], first[1] == second[1]) != (201, 200, True):
        raise AssertionError(f"a repeated intake answered {first} then {second}, not 201 then 200")


def with_the_loop(root: Path) -> None:
    port = free_port()
    child = Child(root, port, "loop", "first")
    child.serving()
    child.recorded()
    intake(child)
    code, lines, err = child.stop(signal.SIGTERM)
    stopped_cleanly(signal.SIGTERM, code, lines, err, '["returned"]')
    if lines[1] != f"Serving on http://127.0.0.1:{port}":
        raise AssertionError(f"the first line said was {lines[1]!r}")
    sent = deliveries(lines)
    if [entry[0] for entry in sent].count("digest") != 1 or not any(
        entry[0] == "notice" for entry in sent
    ):
        raise AssertionError(f"the first run delivered {sent}, not notices and one digest")
    before = child.passes()[0][0]
    time.sleep(0.01)
    again = Child(root, free_port(), "loop", "again")
    again.serving()
    again.recorded(after=before)
    code, more, err = again.stop(signal.SIGTERM)
    stopped_cleanly(signal.SIGTERM, code, more, err, '["returned"]')
    twice = repeated(sent + deliveries(more))
    if twice:
        raise AssertionError(f"after a restart these keys were delivered twice: {twice}")
    with sqlite3.connect(child.database) as db:
        titles = db.execute("SELECT count(*) FROM tasks WHERE source = 'email'").fetchone()
    if titles != (1,):
        raise AssertionError(f"the intake left {titles[0]} email tasks, not 1")


def without_a_notifier(root: Path) -> None:
    port = free_port()
    child = Child(root, port, "cli", "first")
    child.serving()
    intake(child)
    time.sleep(0.5)
    code, lines, err = child.stop(signal.SIGINT)
    stopped_cleanly(signal.SIGINT, code, lines, err, WAITING)
    if lines[1:] != [f"Serving on http://127.0.0.1:{port}", WAITING]:
        raise AssertionError(f"docket run said {lines[1:]}")
    if child.passes():
        raise AssertionError("a loop pass was recorded although no notifier exists")


def main() -> None:
    oracle()
    print("oracle ok")
    if "--oracle-only" in sys.argv:
        print("FAILURES 0")
        return
    failures = 0
    checks = (
        ("with the loop", with_the_loop, "intake served, a clean SIGTERM stop, nothing twice"),
        ("without a notifier", without_a_notifier, "intake served, a clean SIGINT stop, no pass"),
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
