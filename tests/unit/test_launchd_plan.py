"""Phase 5j: the property list, the launchctl command line and the install lines."""

import os
import plistlib
import subprocess
import sys
from datetime import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from docket import launchd, views
from docket.config import Settings

MARK = "Phase 5j given test: remove this marker"
ZONE = "America/New_York"
PROGRAM = Path("/synthetic/bin/docket")
DATA = Path("/synthetic/data")
LOGS = DATA / "logs"
INSTALLED = "Installed local.docket: docket run starts at login and starts again if it stops."
NOTE = "Tokens are read at startup; run docket install again after docket clients add --replace."
# A label that can never be loaded, in another login session: if anything below ever reached the
# real tool, it would still change nothing on this machine.
TARGET = "gui/0/synthetic-5j-label"


def settings(**fields: object) -> Settings:
    """Settings built in memory, never from the environment."""
    return Settings(data_dir=DATA, time_zone=ZONE, **fields)


def stand_in(run: object) -> SimpleNamespace:
    """`subprocess` as `launchd` must see it: its own `run`, the real exception and record.

    The module is replaced rather than `subprocess.run`, so a `from subprocess import run`
    in `launchd` fails the test instead of starting the real launchctl.
    """
    return SimpleNamespace(
        run=run,
        TimeoutExpired=subprocess.TimeoutExpired,
        CompletedProcess=subprocess.CompletedProcess,
    )


@pytest.mark.xfail(reason=MARK, strict=True)
def test_the_label_and_the_agent_path_follow_the_owners_home(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("HOME", str(tmp_path / "elsewhere"))
    expected = tmp_path / "elsewhere" / "Library" / "LaunchAgents" / "local.docket.plist"
    assert launchd.LABEL == "local.docket"
    assert launchd.agent_path() == expected


@pytest.mark.xfail(reason=MARK, strict=True)
def test_the_program_is_the_docket_beside_this_interpreter(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(sys, "executable", "/synthetic/bin/python3.12")
    assert launchd.program_path() == PROGRAM


@pytest.mark.xfail(reason=MARK, strict=True)
def test_the_targets_name_this_login_session(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(os, "getuid", lambda: 501)
    assert launchd.domain_target() == "gui/501"
    assert launchd.service_target() == "gui/501/local.docket"


@pytest.mark.xfail(reason=MARK, strict=True)
def test_the_logs_sit_in_their_own_folder_of_the_data_folder() -> None:
    assert launchd.log_paths(settings()) == (LOGS / "docket.out.log", LOGS / "docket.err.log")


@pytest.mark.xfail(reason=MARK, strict=True)
def test_the_plan_holds_the_program_the_settings_and_nothing_else() -> None:
    assert launchd.plan(settings(), program=PROGRAM, zone=ZONE) == {
        "Label": "local.docket",
        "ProgramArguments": ["/synthetic/bin/docket", "run"],
        "RunAtLoad": True,
        "KeepAlive": True,
        "ThrottleInterval": 10,
        "WorkingDirectory": "/synthetic/data",
        "StandardOutPath": "/synthetic/data/logs/docket.out.log",
        "StandardErrorPath": "/synthetic/data/logs/docket.err.log",
        "EnvironmentVariables": {
            "DOCKET_DATA_DIR": "/synthetic/data",
            "DOCKET_TIME_ZONE": "America/New_York",
            "DOCKET_WORK_MINUTES": "60",
            "DOCKET_WEB_PORT": "8767",
            "DOCKET_DIGEST_TIME": "07:00",
        },
    }


@pytest.mark.xfail(reason=MARK, strict=True)
@pytest.mark.parametrize(
    ("fields", "expected"),
    [
        ({"work_minutes": 90}, ("90", "8767", "07:00")),
        ({"web_port": 9100}, ("60", "9100", "07:00")),
        ({"digest_time": time(6, 30)}, ("60", "8767", "06:30")),
        ({"digest_time": time(0)}, ("60", "8767", "00:00")),
        ({"digest_time": time(23, 59)}, ("60", "8767", "23:59")),
    ],
)
def test_the_plan_passes_each_setting_as_text(
    fields: dict[str, object], expected: tuple[str, str, str]
) -> None:
    variables = launchd.plan(settings(**fields), program=PROGRAM, zone=ZONE)["EnvironmentVariables"]
    assert (
        variables["DOCKET_WORK_MINUTES"],
        variables["DOCKET_WEB_PORT"],
        variables["DOCKET_DIGEST_TIME"],
    ) == expected


@pytest.mark.xfail(reason=MARK, strict=True)
def test_the_plan_is_text_launchd_can_read() -> None:
    found = launchd.plan(settings(), program=PROGRAM, zone=ZONE)
    written = plistlib.dumps(found)
    assert written.startswith(b"<?xml")
    assert plistlib.loads(written) == found


@pytest.mark.xfail(reason=MARK, strict=True)
@pytest.mark.parametrize("code", [0, 3])
def test_launchctl_runs_the_system_tool_and_returns_its_code(
    monkeypatch: pytest.MonkeyPatch, code: int
) -> None:
    calls: list[tuple[list[str], dict[str, object]]] = []

    def fake(command: list[str], **options: object) -> subprocess.CompletedProcess:
        calls.append((command, options))
        return subprocess.CompletedProcess(command, code)

    monkeypatch.setattr(launchd, "subprocess", stand_in(fake))
    assert launchd.run_launchctl("bootout", TARGET) == code
    assert len(calls) == 1
    command, options = calls[0]
    assert command == ["/bin/launchctl", "bootout", TARGET]
    assert options["capture_output"] is True
    assert options["check"] is False
    assert options["timeout"] == launchd.LAUNCHCTL_SECONDS


@pytest.mark.xfail(reason=MARK, strict=True)
def test_a_launchctl_that_hangs_is_a_code_not_a_traceback(monkeypatch: pytest.MonkeyPatch) -> None:
    def hang(command: list[str], **options: object) -> subprocess.CompletedProcess:
        raise subprocess.TimeoutExpired(command, 1)

    monkeypatch.setattr(launchd, "subprocess", stand_in(hang))
    assert launchd.run_launchctl("bootout", TARGET) == launchd.TIMED_OUT
    assert launchd.TIMED_OUT != 0


@pytest.mark.xfail(reason=MARK, strict=True)
def test_the_install_lines_name_the_plist_the_logs_and_the_token_rule() -> None:
    assert views.install_lines("local.docket", "/h/local.docket.plist", "/d/logs") == [
        INSTALLED,
        "Property list: /h/local.docket.plist",
        "Logs: /d/logs",
        NOTE,
    ]


@pytest.mark.xfail(reason=MARK, strict=True)
@pytest.mark.parametrize(
    ("removed", "expected"),
    [
        (True, "Removed local.docket: docket run no longer starts at login."),
        (False, "local.docket was not installed."),
    ],
)
def test_the_uninstall_line_says_what_happened(removed: bool, expected: str) -> None:
    assert views.uninstall_lines("local.docket", removed) == [expected]
