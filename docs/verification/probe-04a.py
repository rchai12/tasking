"""Synthetic MCP-over-HTTP properties: `docket run`, started as a real process with real uvicorn
on 127.0.0.1, serves the MCP endpoint only to the Hermes token; every other credential, and every
other host, is refused with constant text that names no token; the intake API keeps its own port
and its own token; SIGTERM stops both listeners and the process exits 0.

It uses temporary folders, an in-memory keychain in each child and 127.0.0.1 only; no real
Keychain, Hermes, Discord or data. Run from the repository root:
.venv/bin/python docs/verification/probe-04a.py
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
WAIT = 20.0
MCP_PATH = "/mcp"
WAITING = "Reminders are not sent until Discord is connected."
NO_MCP = "MCP is not served: run docket clients add hermes."
UNAUTHORIZED = {"error": "unauthorized"}
WRONG_HOST = {"error": "wrong_host"}
ACCEPT = "application/json, text/event-stream"
BODY = {
    "source": "email",
    "title": "Synthetic probe intake",
    "deadline": None,
    "provider": "gmail",
    "message_id": "probe/1",
    "link": "https://mail.example/probe/1",
}

try:  # The version this SDK speaks, so `initialize` is never refused for the version alone.
    from mcp.types import LATEST_PROTOCOL_VERSION as PROTOCOL
except ImportError:  # pragma: no cover - the constant moved; the fallback keeps the probe honest
    PROTOCOL = "2025-06-18"

# Runs in its own process under one source tree. An in-memory keychain replaces the real one
# before any docket import; the tokens are the first line out. In "hermes" mode a Hermes token
# is issued as well, so the MCP listener starts; in "email" mode it is not.
CHILD = r"""
import json, sys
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
tokens = {"email": issue_token("email")}
if sys.argv[2] == "hermes":
    tokens["hermes"] = issue_token("hermes")
print(json.dumps(tokens), flush=True)
from docket.cli import app
app(["run"], prog_name="docket")
"""


def oracle() -> None:
    assert leaked("nothing here", {"a": "b"}) == []
    assert leaked("the token abc123 leaked", {"hermes": "abc123"}) == ["hermes"]
    assert first_data('event: message\ndata: {"id": 1}\n\n') == {"id": 1}
    assert first_data("not an event stream") is None
    assert first_data('{"id": 2}') == {"id": 2}


def leaked(text: str, tokens: dict) -> list:
    """Which tokens appear in text that the app sent back."""
    return sorted(name for name, value in tokens.items() if value and value in text)


def first_data(text: str):
    """The first JSON object of an SSE body, or of a plain JSON body."""
    for line in text.splitlines():
        if line.startswith("data:"):
            return json.loads(line[len("data:") :].strip())
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return None


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def closed(port: int) -> bool:
    try:
        socket.create_connection(("127.0.0.1", port), timeout=2).close()
    except OSError:
        return True
    return False


class Child:
    def __init__(self, folder: Path, mode: str) -> None:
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
            [sys.executable, "-I", "-c", CHILD, str(ROOT / "src"), mode],
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        first = self.process.stdout.readline()
        if not first:
            self.fail("stopped before it issued a token")
        self.tokens = json.loads(first)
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

    def mcp_call(self, body: dict, *, token: str | None, host: str | None = None) -> tuple:
        headers = {"Content-Type": "application/json", "Accept": ACCEPT}
        if token is not None:
            headers["Authorization"] = f"Bearer {token}"
        if host is not None:
            headers["Host"] = host
        return self.ask(self.mcp, MCP_PATH, body, headers)

    def initialize(self, *, token: str | None, host: str | None = None) -> tuple:
        body = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "initialize",
            "params": {
                "protocolVersion": PROTOCOL,
                "capabilities": {},
                "clientInfo": {"name": "probe-04a", "version": "0"},
            },
        }
        return self.mcp_call(body, token=token, host=host)

    def post_task(self, token: str, key: str) -> tuple:
        headers = {
            "Authorization": f"Bearer {token}",
            "Idempotency-Key": key,
            "Content-Type": "application/json",
        }
        status, _, text = self.ask(self.web, "/tasks", BODY, headers)
        return status, json.loads(text)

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


def refused(child: Child, what: str, answer: tuple, status: int, body: dict) -> None:
    code, headers, text = answer
    found = {key.lower(): value for key, value in headers.items()}
    if (code, first_data(text)) != (status, body):
        raise AssertionError(f"{what} answered {code} {text.strip()[:80]!r}, not {status} {body}")
    if status == 401 and found.get("www-authenticate") != "Bearer":
        raise AssertionError(f"{what} carried no Bearer challenge: {found.get('www-authenticate')}")
    if status != 401 and "www-authenticate" in found:
        raise AssertionError(f"{what} carried a challenge it should not: {found}")
    if found.get("cache-control") != "no-store":
        raise AssertionError(f"{what} was cacheable: {found.get('cache-control')}")
    spilled = leaked(text + json.dumps(found), child.tokens)
    if spilled:
        raise AssertionError(f"{what} named these tokens: {spilled}")


def with_hermes(root: Path) -> None:
    child = Child(root, "hermes")
    child.serving(child.web)
    child.serving(child.mcp)
    hermes, email = child.tokens["hermes"], child.tokens["email"]

    refused(child, "a call with no token", child.initialize(token=None), 401, UNAUTHORIZED)
    wrong = child.initialize(token="synthetic-wrong-token-04a")
    refused(child, "a call with a wrong token", wrong, 401, UNAUTHORIZED)
    refused(child, "a call with the email token", child.initialize(token=email), 401, UNAUTHORIZED)
    elsewhere = child.initialize(token=hermes, host="example.com")
    refused(child, "a call from another host", elsewhere, 400, WRONG_HOST)

    code, _, text = child.initialize(token=hermes)
    answered = first_data(text)
    if code != 200 or not isinstance(answered, dict) or "result" not in answered:
        raise AssertionError(f"an authorized initialize answered {code} {text.strip()[:120]!r}")
    if "docket" not in json.dumps(answered["result"]):
        raise AssertionError(f"initialize did not name the docket server: {answered['result']}")

    first, second = child.post_task(email, "probe:1"), child.post_task(email, "probe:1")
    if (first[0], second[0], first[1] == second[1]) != (201, 200, True):
        raise AssertionError(f"a repeated intake answered {first} then {second}")
    status, _, body = child.ask(
        child.web,
        "/tasks",
        BODY,
        {"Authorization": f"Bearer {hermes}", "Idempotency-Key": "probe:2"},
    )
    if (status, first_data(body)) != (401, UNAUTHORIZED):
        raise AssertionError(f"intake took the Hermes token: {status} {body.strip()[:80]!r}")

    code, lines, err = child.stop(signal.SIGTERM)
    stopped_cleanly(signal.SIGTERM, code, err)
    expected = [
        f"Serving on http://127.0.0.1:{child.web}",
        f"MCP on http://127.0.0.1:{child.mcp}{MCP_PATH}",
        WAITING,
    ]
    if lines[1:] != expected:
        raise AssertionError(f"docket run said {lines[1:]}, not {expected}")
    with sqlite3.connect(child.database) as db:
        made = db.execute("SELECT count(*) FROM tasks WHERE source = 'email'").fetchone()
    if made != (1,):
        raise AssertionError(f"the intake left {made[0]} email tasks, not 1")


def without_hermes(root: Path) -> None:
    child = Child(root, "email")
    child.serving(child.web)
    if not closed(child.mcp):
        child.fail(f"listened on the MCP port {child.mcp} with no Hermes token")
    first = child.post_task(child.tokens["email"], "probe:1")[0]
    second = child.post_task(child.tokens["email"], "probe:1")[0]
    if (first, second) != (201, 200):
        raise AssertionError(f"a repeated intake answered {first} then {second}, not 201 then 200")
    code, lines, err = child.stop(signal.SIGINT)
    stopped_cleanly(signal.SIGINT, code, err)
    expected = [f"Serving on http://127.0.0.1:{child.web}", NO_MCP, WAITING]
    if lines[1:] != expected:
        raise AssertionError(f"docket run said {lines[1:]}, not {expected}")


def main() -> None:
    oracle()
    print("oracle ok")
    if "--oracle-only" in sys.argv:
        print("FAILURES 0")
        return
    failures = 0
    checks = (
        ("with a hermes token", with_hermes, "only Hermes reaches MCP, intake unchanged, exit 0"),
        ("without a hermes token", without_hermes, "no MCP listener, intake served, exit 0"),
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
