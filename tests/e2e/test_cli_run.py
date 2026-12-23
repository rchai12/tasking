"""Phase 5g: `docket run` serves the API and says reminders wait for Discord."""

import sqlite3
from pathlib import Path

import pytest
import uvicorn
from keyring.errors import KeyringError

from docket.clients import issue_token
from tests.fakes import FakeKeychain
from tests.support import run

MARK = "Phase 5g given test: remove this marker when docket run serves the API and the loop"
MARK_4B = "Phase 4b given test: remove this marker"


@pytest.fixture
def ran(monkeypatch: pytest.MonkeyPatch) -> list[dict[str, object]]:
    calls: list[dict[str, object]] = []
    monkeypatch.setattr(uvicorn, "run", lambda app, **kwargs: calls.append(kwargs))
    monkeypatch.setenv("DOCKET_TIME_ZONE", "America/New_York")
    return calls


@pytest.mark.xfail(reason=MARK_4B, strict=True)
def test_run_says_where_and_that_reminders_are_queued(
    fake_keychain: FakeKeychain, ran: list, tmp_path: Path
) -> None:
    issue_token("email")
    result = run("run")
    assert (result.exit_code, result.stderr) == (0, "")
    assert result.stdout.splitlines() == [
        "Serving on http://127.0.0.1:8767",
        "MCP is not served: run docket clients add hermes.",
        "Reminders are queued for Hermes to claim.",
    ]
    assert [(call["host"], call["port"]) for call in ran] == [("127.0.0.1", 8767)]
    with sqlite3.connect(tmp_path / "data" / "docket.sqlite3") as db:
        # The loop runs with no notifier now, so the stop can arrive before or after its first
        # pass and the row count is 0 or 1. test_service.py pins the pass itself.
        assert db.execute("SELECT count(*) FROM loop_status").fetchone()[0] in (0, 1)


@pytest.mark.parametrize(
    ("setup", "message"),
    [
        ("none", "No clients yet: run docket clients add email."),
        ("keychain", "keychain unavailable: client.email"),
        ("port", "DOCKET_WEB_PORT must be 1024 to 65535"),
        ("schema", "unsupported schema version: 99"),
        ("zone", "DOCKET_TIME_ZONE is not set"),
        ("digest", "DOCKET_DIGEST_TIME must be HH:MM"),
    ],
    ids=["no-clients", "keychain-down", "bad-port", "newer-store", "no-zone", "bad-digest-time"],
)
def test_run_refuses_to_start(
    fake_keychain: FakeKeychain,
    ran: list,
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    setup: str,
    message: str,
) -> None:
    if setup != "none":
        issue_token("email")
    if setup == "keychain":
        fake_keychain.error = KeyringError("backend detail")
    if setup == "port":
        monkeypatch.setenv("DOCKET_WEB_PORT", "80")
    if setup == "schema":
        (tmp_path / "data").mkdir(mode=0o700)
        connection = sqlite3.connect(tmp_path / "data" / "docket.sqlite3")
        connection.execute("PRAGMA user_version = 99")
        connection.close()
    if setup == "zone":
        monkeypatch.delenv("DOCKET_TIME_ZONE")
    if setup == "digest":
        monkeypatch.setenv("DOCKET_DIGEST_TIME", "7:00")
    result = run("run")
    assert (result.exit_code, result.stdout, result.stderr) == (1, "", message + "\n")
    assert ran == []


def test_a_missing_zone_leaves_no_data_folder(
    fake_keychain: FakeKeychain, ran: list, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.delenv("DOCKET_TIME_ZONE")
    issue_token("email")
    assert run("run").exit_code == 1
    assert not (tmp_path / "data").exists()
