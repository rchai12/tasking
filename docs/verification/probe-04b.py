"""Synthetic queue-only properties: `docket run`, started as a real process with real uvicorn on
127.0.0.1 and no notifier, queues an overdue task's notice and the day's digest by itself; Hermes
reads them over MCP with `list_sends` and `get_status`; no answer carries the stored retry key;
nothing is ever marked sent or claimed; and without a Hermes token the loop still queues.

It uses temporary folders, an in-memory keychain in each child and 127.0.0.1 only; no real
Keychain, Hermes, Discord or data. Run from the repository root:
.venv/bin/python docs/verification/probe-04b.py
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
QUEUEING = "Reminders are queued for Hermes to claim."
NO_MCP = "MCP is not served: run docket clients add hermes."
ACCEPT = "application/json, text/event-stream"
TITLE = "Synthetic probe overdue"
NOTICES = (
    "Time to start.",
    "Are you working on this?",
    "This is due soon.",
    "This is now due.",
    "This is late.",
)
BODY = {
    "source": "email",
    "title": TITLE,
    "deadline": {"date": "2026-12-01", "time": "09:00", "time_zone": "UTC"},
    "provider": "gmail",
    "message_id": "probe/4b",
    "link": "https://mail.example/probe/4b",
}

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
    assert first_data('event: message\ndata: {"id": 1}\n\n') == {"id": 1}
    assert first_data("not an event stream") is None
    assert first_data('{"id": 2}') == {"id": 2}
    assert only("post", [{"kind": "post", "id": "p1"}, {"kind": "digest"}]) == {
        "kind": "post",
        "id": "p1",
    }
    assert only("digest", [{"kind": "post"}]) is None


def first_data(text: str):
    """The first JSON object of an SSE body, or of a plain JSON body."""
    for line in text.splitlines():
        if line.startswith("data:"):
            return json.loads(line[len("data:") :].strip())
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return None


def only(kind: str, sends: list):
    """The one send of this kind, or None when there is not exactly one."""
    found = [send for send in sends if send.get("kind") == kind]
    return found[0] if len(found) == 1 else None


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

    def tool(self, name: str) -> tuple:
        """Call one no-argument tool as Hermes, and return the raw body and its structure."""
        body = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": name, "arguments": {}},
        }
        headers = {
            "Content-Type": "application/json",
            "Accept": ACCEPT,
            "Authorization": f"Bearer {self.tokens['hermes']}",
        }
        status, _, text = self.ask(self.mcp, MCP_PATH, body, headers)
        answered = first_data(text)
        if status != 200 or not isinstance(answered, dict) or "result" not in answered:
            raise AssertionError(f"{name} answered {status} {text.strip()[:160]!r}")
        result = answered["result"]
        if result.get("isError"):
            raise AssertionError(f"{name} answered an error: {json.dumps(result)[:160]}")
        structured = result.get("structuredContent")
        if not isinstance(structured, dict):
            raise AssertionError(f"{name} carried no structured content: {json.dumps(result)[:160]}")
        return text, structured

    def post_task(self, token: str, key: str) -> tuple:
        headers = {
            "Authorization": f"Bearer {token}",
            "Idempotency-Key": key,
            "Content-Type": "application/json",
        }
        status, _, text = self.ask(self.web, "/tasks", BODY, headers)
        return status, json.loads(text)

    def rows(self, sql: str) -> list:
        with sqlite3.connect(self.database) as db:
            return db.execute(sql).fetchall()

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

    def queued(self) -> tuple:
        """Wait until the loop has queued the notice and the digest, and return their keys."""
        until = time.monotonic() + WAIT
        while time.monotonic() < until:
            if self.process.poll() is not None:
                self.fail("stopped before it queued anything")
            posts = self.rows("SELECT key, claimed_at, sent_at FROM posts")
            digests = self.rows("SELECT key, claimed_at, sent_at FROM digests")
            if posts and digests:
                return posts[0], digests[0]
            time.sleep(0.05)
        self.fail(f"queued no notice and digest within {WAIT:.0f} seconds")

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


def with_hermes(root: Path) -> None:
    child = Child(root, "hermes")
    child.serving(child.web)
    child.serving(child.mcp)

    made = child.post_task(child.tokens["email"], "probe:1")
    if made[0] != 201:
        raise AssertionError(f"the intake answered {made}, not 201")

    (post_key, post_claim, post_sent), (digest_key, digest_claim, digest_sent) = child.queued()
    if (post_claim, post_sent, digest_claim, digest_sent) != (None, None, None, None):
        raise AssertionError(
            "the loop claimed or sent what it queued: "
            f"post {post_claim!r} {post_sent!r}, digest {digest_claim!r} {digest_sent!r}"
        )

    raw, listed = child.tool("list_sends")
    sends = listed.get("sends")
    if not isinstance(sends, list) or len(sends) != 2:
        raise AssertionError(f"list_sends answered {json.dumps(listed)[:200]}, not two sends")
    post, digest = only("post", sends), only("digest", sends)
    if post is None or digest is None:
        raise AssertionError(f"list_sends answered {[send.get('kind') for send in sends]}")
    if (post["title"], post["task_id"], post["claimed_at"]) != (TITLE, "t1", None):
        raise AssertionError(f"the queued notice read back as {json.dumps(post)[:200]}")
    if post["text"] not in NOTICES:
        raise AssertionError(f"the notice text was {post['text']!r}, not one of the five")
    if digest["day"] is None or not digest["heading"]:
        raise AssertionError(f"the queued digest read back as {json.dumps(digest)[:200]}")
    if [line["title"] for line in digest["lines"]] != [TITLE]:
        raise AssertionError(f"the digest listed {json.dumps(digest['lines'])[:200]}")
    for name in ("key", "retry_key", "request_key"):
        if any(name in send for send in sends):
            raise AssertionError(f"a send carried a {name} field: {json.dumps(sends)[:200]}")
    for stored in (post_key, digest_key):
        if stored in raw:
            raise AssertionError("list_sends gave away a stored retry key")

    status_raw, status = child.tool("get_status")
    loop, queue = status.get("loop"), status.get("queue")
    if not isinstance(loop, dict) or "queued" not in loop:
        raise AssertionError(f"get_status answered {json.dumps(status)[:200]}")
    if (queue["posts"], queue["digests"]) != (1, 1):
        raise AssertionError(f"get_status counted {queue}, not one post and one digest")
    for stored in (post_key, digest_key):
        if stored in status_raw:
            raise AssertionError("get_status gave away a stored retry key")

    both = "SELECT claimed_at, sent_at FROM posts UNION SELECT claimed_at, sent_at FROM digests"
    still = child.rows(both)
    if still != [(None, None)]:
        raise AssertionError(f"reading the queue changed it: {still}")

    code, lines, err = child.stop(signal.SIGTERM)
    stopped_cleanly(signal.SIGTERM, code, err)
    expected = [
        f"Serving on http://127.0.0.1:{child.web}",
        f"MCP on http://127.0.0.1:{child.mcp}{MCP_PATH}",
        QUEUEING,
    ]
    if lines[1:] != expected:
        raise AssertionError(f"docket run said {lines[1:]}, not {expected}")


def without_hermes(root: Path) -> None:
    child = Child(root, "email")
    child.serving(child.web)
    if not closed(child.mcp):
        child.fail(f"listened on the MCP port {child.mcp} with no Hermes token")
    made = child.post_task(child.tokens["email"], "probe:1")
    if made[0] != 201:
        raise AssertionError(f"the intake answered {made}, not 201")
    child.queued()
    code, lines, err = child.stop(signal.SIGINT)
    stopped_cleanly(signal.SIGINT, code, err)
    expected = [f"Serving on http://127.0.0.1:{child.web}", NO_MCP, QUEUEING]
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
        ("with a hermes token", with_hermes, "the loop queues, Hermes reads it, no key leaks"),
        ("without a hermes token", without_hermes, "the loop queues with no listener, exit 0"),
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
