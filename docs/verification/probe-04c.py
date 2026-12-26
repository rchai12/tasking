"""Synthetic claim properties: `docket run`, started as a real process with real uvicorn on
127.0.0.1 and no notifier, queues an overdue task's notice and the day's digest; Hermes claims
both over MCP and gets each one with the retry key the loop stored; `list_sends` still answers no
key; acknowledging marks one sent and is a no-op the second time; reporting a failure releases
the other claim and nothing else; a wrong key and an unknown id are refused by code; and a claim
without the Hermes token is refused and changes nothing.

The child creates the overdue task through its own store **before** it starts the service, as
probe-04b.py and probe-05g.py do, so the loop's first pass already has something to queue. A task
created from outside, after the web port opens, would be missed by that first pass and wait a
whole `reminders.LOOP_SECONDS` for the next one.

The five-minute claim expiry is not probed: proving it against a real child would mean a
five-minute wait. `tests/integration/test_send_lookups.py` proves it at the store in milliseconds.

It uses temporary folders, an in-memory keychain in each child and 127.0.0.1 only; no real
Keychain, Hermes or data. Run from the repository root:
.venv/bin/python docs/verification/probe-04c.py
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
ACCEPT = "application/json, text/event-stream"
TITLE = "Synthetic probe overdue"
NOTICES = (
    "Time to start.",
    "Are you working on this?",
    "This is due soon.",
    "This is now due.",
    "This is late.",
)
# Runs in its own process under one source tree. An in-memory keychain replaces the real one
# before any docket import; the tokens are the first line out. The task is 60 hours overdue, so
# it is past its last late reminder by today's midnight slot whatever the hour, which is what
# makes both the notice and the digest claimable.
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
tokens = {"email": issue_token("email"), "hermes": issue_token("hermes")}
print(json.dumps(tokens), flush=True)
from docket import clock, core
from docket.config import get_settings
from docket.deadlines import Deadline
from docket.store import open_store
with open_store(get_settings()) as store:
    core.create_task(store, title="Synthetic probe overdue", source="owner",
                     deadline=Deadline(clock.now() - timedelta(hours=60), "UTC", True))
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
    assert coded({"isError": True, "content": [{"text": "... tool x: wrong_key"}]}) == "wrong_key"
    assert coded({"isError": True, "content": []}) == ""
    assert coded({"structuredContent": {}}) is None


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


def coded(result: dict):
    """The refusal code a failed tool result ends with, or None when it did not fail."""
    if not result.get("isError"):
        return None
    texts = [part.get("text", "") for part in result.get("content", [])]
    return texts[0].rsplit(": ", 1)[-1].strip() if texts else ""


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

    def tool(self, name: str, arguments: dict) -> tuple:
        """Call one tool as Hermes and require a structured answer."""
        status, text, result = self.attempt(name, arguments)
        if status != 200 or not isinstance(result, dict):
            raise AssertionError(f"{name} answered {status} {text.strip()[:160]!r}")
        if result.get("isError"):
            raise AssertionError(f"{name} answered an error: {json.dumps(result)[:160]}")
        structured = result.get("structuredContent")
        if not isinstance(structured, dict):
            raise AssertionError(f"{name} carried no structured content: {json.dumps(result)[:160]}")
        return text, structured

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

    def sends(self) -> tuple:
        """The one post row and the one digest row, as (id, key, claimed_at, sent_at)."""
        posts = self.rows("SELECT number, key, claimed_at, sent_at FROM posts")
        digests = self.rows("SELECT number, key, claimed_at, sent_at FROM digests")
        if len(posts) != 1 or len(digests) != 1:
            raise AssertionError(f"the store held {len(posts)} posts and {len(digests)} digests")
        return posts[0], digests[0]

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

    def queued(self) -> None:
        """Wait until the loop has queued both the notice and the day's digest."""
        until = time.monotonic() + WAIT
        while time.monotonic() < until:
            if self.process.poll() is not None:
                self.fail("stopped before it queued anything")
            posts = self.rows("SELECT key FROM posts")
            digests = self.rows("SELECT key FROM digests")
            if posts and digests:
                return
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


def started(root: Path) -> Child:
    child = Child(root)
    child.serving(child.web)
    child.serving(child.mcp)
    child.queued()
    return child


def claims(root: Path) -> None:
    child = started(root)
    (_, post_key, post_claim, post_sent), (_, digest_key, _, digest_sent) = child.sends()
    if (post_claim, post_sent, digest_sent) != (None, None, None):
        raise AssertionError(f"the loop claimed or sent what it queued: {child.sends()}")

    claimed = child.tool("claim_sends", {})[1]
    sends = claimed.get("sends")
    if not isinstance(sends, list) or len(sends) != 2:
        raise AssertionError(f"claim_sends answered {json.dumps(claimed)[:200]}, not two sends")
    post, digest = only("post", sends), only("digest", sends)
    if post is None or digest is None:
        raise AssertionError(f"claim_sends answered {[send.get('kind') for send in sends]}")
    if (post["key"], digest["key"]) != (post_key, digest_key):
        raise AssertionError("a claimed send did not carry the key the loop stored")
    if (post["title"], post["task_id"]) != (TITLE, "t1") or post["text"] not in NOTICES:
        raise AssertionError(f"the claimed notice read back as {json.dumps(post)[:200]}")
    if [line["title"] for line in digest["lines"]] != [TITLE]:
        raise AssertionError(f"the claimed digest listed {json.dumps(digest['lines'])[:200]}")
    if post["claimed_at"] is None or digest["claimed_at"] is None:
        raise AssertionError("a claimed send came back with no claimed_at")

    held = child.sends()
    if [row for row in held if row[2] is None or row[3] is not None]:
        raise AssertionError(f"the claim did not hold both sends unsent: {held}")

    again = child.tool("claim_sends", {})[1]
    if again != {"sends": []}:
        raise AssertionError(f"a second claim answered {json.dumps(again)[:200]}, not nothing")

    listed_raw, listed = child.tool("list_sends", {})
    for send in listed["sends"]:
        if [name for name in send if "key" in name]:
            raise AssertionError(f"list_sends carried a key field: {json.dumps(send)[:200]}")
    for stored in (post_key, digest_key):
        if stored in listed_raw:
            raise AssertionError("list_sends gave away a stored retry key")

    state = child.tool("acknowledge", {"id": post["id"], "key": post_key})[1]
    if (state["changed"], state["sent_at"] is None) != (True, False):
        raise AssertionError(f"acknowledge answered {json.dumps(state)[:200]}")
    repeated = child.tool("acknowledge", {"id": post["id"], "key": post_key})[1]
    if repeated["changed"] is not False or repeated["sent_at"] != state["sent_at"]:
        raise AssertionError(f"acknowledging again answered {json.dumps(repeated)[:200]}")

    failed = child.tool("report_failed", {"id": digest["id"], "key": digest_key})[1]
    if (failed["changed"], failed["claimed_at"], failed["sent_at"]) != (True, None, None):
        raise AssertionError(f"report_failed answered {json.dumps(failed)[:200]}")

    (_, _, _, post_sent), (_, _, digest_claim, digest_sent) = child.sends()
    if post_sent is None:
        raise AssertionError("the acknowledged notice was not marked sent")
    if (digest_claim, digest_sent) != (None, None):
        raise AssertionError(f"the released digest read {digest_claim!r} {digest_sent!r}")

    wrong = child.refused("acknowledge", {"id": digest["id"], "key": "k-not-the-key"})
    unknown = child.refused("acknowledge", {"id": "p999", "key": post_key})
    if (wrong, unknown) != ("wrong_key", "unknown_send"):
        raise AssertionError(f"the refusals were {wrong!r} and {unknown!r}")

    code, lines, err = child.stop(signal.SIGTERM)
    stopped_cleanly(signal.SIGTERM, code, err)
    expected = [
        f"Serving on http://127.0.0.1:{child.web}",
        f"MCP on http://127.0.0.1:{child.mcp}{MCP_PATH}",
        QUEUEING,
    ]
    if lines[1:] != expected:
        raise AssertionError(f"docket run said {lines[1:]}, not {expected}")


def no_token(root: Path) -> None:
    child = started(root)
    for token in ("synthetic-wrong-token-4c", ""):
        status, text, _ = child.attempt("claim_sends", {}, token=token)
        if status != 401:
            raise AssertionError(f"a claim with {token!r} answered {status}, not 401: {text[:160]}")
    (_, _, post_claim, post_sent), (_, _, digest_claim, digest_sent) = child.sends()
    if (post_claim, post_sent, digest_claim, digest_sent) != (None, None, None, None):
        raise AssertionError("a refused claim changed the queue")
    code, lines, err = child.stop(signal.SIGINT)
    stopped_cleanly(signal.SIGINT, code, err)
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
        ("claim, acknowledge and release", claims, "one claim carries the keys, the rest is kept"),
        ("a claim without the token", no_token, "401 and the queue is untouched"),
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
