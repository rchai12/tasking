"""Phase 5j: `docket install` and `docket uninstall` through the CLI, with a launchctl double."""

import plistlib
import sys
from pathlib import Path

import pytest

from docket import launchd
from docket.clients import issue_token
from docket.server import NO_CLIENTS_MESSAGE
from tests.fakes import FakeKeychain
from tests.support import run

MARK = "Phase 5j given test: remove this marker"
ZONE = "America/New_York"
PLIST = "local.docket.plist"
INSTALLED = "Installed local.docket: docket run starts at login and starts again if it stops."
NOTE = "Tokens are read at startup; run docket install again after docket clients add --replace."
REMOVED = "Removed local.docket: docket run no longer starts at login."
MISSING = "local.docket was not installed."


@pytest.fixture(autouse=True)
def launchctl(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, ...]]:
    """No test in this file may reach the real launchctl: every call is recorded instead."""
    calls: list[tuple[str, ...]] = []
    monkeypatch.setattr(launchd, "run_launchctl", lambda *args: calls.append(args) or 0)
    return calls


@pytest.fixture
def program(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """A synthetic `docket` program beside a synthetic interpreter."""
    folder = tmp_path / "bin"
    folder.mkdir()
    made = folder / "docket"
    made.write_text("#!/bin/sh\n")
    monkeypatch.setattr(sys, "executable", str(folder / "python"))
    return made


@pytest.fixture
def ready(monkeypatch: pytest.MonkeyPatch, fake_keychain: FakeKeychain, program: Path) -> Path:
    """The home zone and one client token: what an install needs besides the program."""
    monkeypatch.setenv("DOCKET_TIME_ZONE", ZONE)
    issue_token("email")
    return program


def agent(tmp_path: Path) -> Path:
    return tmp_path / "home" / "Library" / "LaunchAgents" / PLIST


@pytest.mark.xfail(reason=MARK, strict=True)
def test_install_says_what_it_did(ready: Path, tmp_path: Path) -> None:
    result = run("install")
    assert (result.exit_code, result.stderr) == (0, "")
    assert result.stdout.splitlines() == [
        INSTALLED,
        f"Property list: {agent(tmp_path)}",
        f"Logs: {tmp_path / 'data' / 'logs'}",
        NOTE,
    ]
    assert agent(tmp_path).is_file()


@pytest.mark.xfail(reason=MARK, strict=True)
def test_install_writes_the_settings_this_command_ran_with(
    ready: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("DOCKET_WORK_MINUTES", "90")
    monkeypatch.setenv("DOCKET_WEB_PORT", "9100")
    monkeypatch.setenv("DOCKET_DIGEST_TIME", "06:30")
    assert run("install").exit_code == 0
    found = plistlib.loads(agent(tmp_path).read_bytes())
    assert found["EnvironmentVariables"] == {
        "DOCKET_DATA_DIR": str(tmp_path / "data"),
        "DOCKET_TIME_ZONE": ZONE,
        "DOCKET_WORK_MINUTES": "90",
        "DOCKET_WEB_PORT": "9100",
        "DOCKET_DIGEST_TIME": "06:30",
    }
    assert found["ProgramArguments"] == [str(ready), "run"]


@pytest.mark.xfail(reason=MARK, strict=True)
def test_install_refuses_without_a_home_zone(
    program: Path, launchctl: list[tuple[str, ...]], tmp_path: Path
) -> None:
    result = run("install")
    assert (result.exit_code, result.stdout, result.stderr) == (
        1,
        "",
        "DOCKET_TIME_ZONE is not set\n",
    )
    assert not (tmp_path / "data").exists()
    assert launchctl == []


@pytest.mark.xfail(reason=MARK, strict=True)
def test_install_refuses_without_a_client_token(
    monkeypatch: pytest.MonkeyPatch,
    fake_keychain: FakeKeychain,
    program: Path,
    launchctl: list[tuple[str, ...]],
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("DOCKET_TIME_ZONE", ZONE)
    result = run("install")
    assert (result.exit_code, result.stdout) == (1, "")
    assert result.stderr == NO_CLIENTS_MESSAGE + "\n"
    assert not agent(tmp_path).exists()
    assert launchctl == []


@pytest.mark.xfail(reason=MARK, strict=True)
def test_install_refuses_when_launchctl_cannot_load_it(
    ready: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def failing(*args: str) -> int:
        return 1 if args[0] == "bootstrap" else 0

    monkeypatch.setattr(launchd, "run_launchctl", failing)
    result = run("install")
    assert (result.exit_code, result.stdout) == (1, "")
    assert result.stderr == "launchctl could not load local.docket.\n"
    assert agent(tmp_path).is_file()


@pytest.mark.xfail(reason=MARK, strict=True)
def test_install_run_twice_leaves_one_agent(ready: Path, tmp_path: Path) -> None:
    assert run("install").exit_code == 0
    assert run("install").exit_code == 0
    assert [path.name for path in agent(tmp_path).parent.iterdir()] == [PLIST]


@pytest.mark.xfail(reason=MARK, strict=True)
def test_uninstall_removes_the_agent(ready: Path, tmp_path: Path) -> None:
    assert run("install").exit_code == 0
    result = run("uninstall")
    assert (result.exit_code, result.stdout, result.stderr) == (0, REMOVED + "\n", "")
    assert not agent(tmp_path).exists()


@pytest.mark.xfail(reason=MARK, strict=True)
def test_uninstall_without_an_install_is_quiet(tmp_path: Path) -> None:
    result = run("uninstall")
    assert (result.exit_code, result.stdout, result.stderr) == (0, MISSING + "\n", "")
    assert not agent(tmp_path).exists()


@pytest.mark.xfail(reason=MARK, strict=True)
def test_uninstall_keeps_the_logs_and_the_data_folder(ready: Path, tmp_path: Path) -> None:
    assert run("install").exit_code == 0
    assert run("uninstall").exit_code == 0
    assert (tmp_path / "data" / "logs" / "docket.out.log").is_file()
    assert (tmp_path / "data" / "logs" / "docket.err.log").is_file()


@pytest.mark.xfail(reason=MARK, strict=True)
@pytest.mark.parametrize("command", ["install", "uninstall"])
def test_each_new_command_is_registered(command: str) -> None:
    assert run(command, "--help").exit_code == 0
