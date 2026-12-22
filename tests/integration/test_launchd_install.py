"""Phase 5j: `launchd.install` and `uninstall`, on a throwaway home with a launchctl double."""

import os
import plistlib
import stat
import sys
from pathlib import Path

import pytest

from docket import launchd
from docket.clients import issue_token
from docket.config import ConfigError, get_settings
from docket.launchd import LaunchdError
from docket.server import NO_CLIENTS_MESSAGE, ServeError
from tests.fakes import FakeKeychain

MARK = "Phase 5j given test: remove this marker"
ZONE = "America/New_York"
PLIST = "local.docket.plist"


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


def logs(tmp_path: Path) -> Path:
    return tmp_path / "data" / "logs"


def mode(path: Path) -> int:
    return stat.S_IMODE(path.stat().st_mode)


@pytest.mark.xfail(reason=MARK, strict=True)
def test_an_install_writes_the_plist_and_loads_it(
    ready: Path, launchctl: list[tuple[str, ...]], tmp_path: Path
) -> None:
    installed = launchd.install(get_settings())
    assert (installed.label, installed.plist, installed.program) == (
        "local.docket",
        agent(tmp_path),
        ready,
    )
    assert installed.logs == logs(tmp_path)
    found = plistlib.loads(agent(tmp_path).read_bytes())
    assert found["ProgramArguments"] == [str(ready), "run"]
    assert (found["RunAtLoad"], found["KeepAlive"], found["ThrottleInterval"]) == (True, True, 10)
    assert launchctl == [
        ("bootout", f"gui/{os.getuid()}/local.docket"),
        ("bootstrap", f"gui/{os.getuid()}", str(agent(tmp_path))),
    ]


@pytest.mark.xfail(reason=MARK, strict=True)
def test_the_plist_the_logs_and_the_data_folder_are_private(ready: Path, tmp_path: Path) -> None:
    launchd.install(get_settings())
    out, err = launchd.log_paths(get_settings())
    assert (mode(agent(tmp_path)), mode(logs(tmp_path))) == (0o600, 0o700)
    assert (mode(out), mode(err)) == (0o600, 0o600)
    assert mode(tmp_path / "data") == 0o700
    assert (out.name, err.name) == ("docket.out.log", "docket.err.log")


@pytest.mark.xfail(reason=MARK, strict=True)
def test_installing_again_rewrites_the_plist_and_loads_it_again(
    ready: Path, launchctl: list[tuple[str, ...]], tmp_path: Path
) -> None:
    launchd.install(get_settings())
    first = agent(tmp_path).read_bytes()
    launchd.install(get_settings())
    assert agent(tmp_path).read_bytes() == first
    assert [path.name for path in agent(tmp_path).parent.iterdir()] == [PLIST]
    assert [verb for verb, *_rest in launchctl] == ["bootout", "bootstrap", "bootout", "bootstrap"]


@pytest.mark.xfail(reason=MARK, strict=True)
def test_an_existing_log_keeps_its_lines_and_becomes_private(ready: Path, tmp_path: Path) -> None:
    logs(tmp_path).mkdir(parents=True)
    out = logs(tmp_path) / "docket.out.log"
    out.write_text("an earlier run\n")
    out.chmod(0o644)
    launchd.install(get_settings())
    assert out.read_text() == "an earlier run\n"
    assert mode(out) == 0o600


@pytest.mark.xfail(reason=MARK, strict=True)
def test_a_missing_zone_is_refused_before_anything_is_written(
    program: Path, launchctl: list[tuple[str, ...]], tmp_path: Path
) -> None:
    with pytest.raises(ConfigError) as raised:
        launchd.install(get_settings())
    assert str(raised.value) == "DOCKET_TIME_ZONE is not set"
    assert not (tmp_path / "data").exists()
    assert not (tmp_path / "home" / "Library").exists()
    assert launchctl == []


@pytest.mark.xfail(reason=MARK, strict=True)
def test_a_missing_program_is_refused_before_the_keychain_is_read(
    monkeypatch: pytest.MonkeyPatch,
    fake_keychain: FakeKeychain,
    launchctl: list[tuple[str, ...]],
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("DOCKET_TIME_ZONE", ZONE)
    monkeypatch.setattr(sys, "executable", str(tmp_path / "empty" / "python"))
    with pytest.raises(LaunchdError) as raised:
        launchd.install(get_settings())
    assert str(raised.value) == launchd.NO_PROGRAM_MESSAGE
    assert launchd.NO_PROGRAM_MESSAGE == "No docket program beside this interpreter."
    assert not (tmp_path / "data").exists()
    assert launchctl == []


@pytest.mark.xfail(reason=MARK, strict=True)
def test_no_client_token_is_refused_with_the_same_sentence_as_serve(
    monkeypatch: pytest.MonkeyPatch,
    fake_keychain: FakeKeychain,
    program: Path,
    launchctl: list[tuple[str, ...]],
    tmp_path: Path,
) -> None:
    monkeypatch.setenv("DOCKET_TIME_ZONE", ZONE)
    with pytest.raises(ServeError) as raised:
        launchd.install(get_settings())
    assert str(raised.value) == NO_CLIENTS_MESSAGE
    assert not (tmp_path / "data").exists()
    assert not (tmp_path / "home" / "Library").exists()
    assert launchctl == []


@pytest.mark.xfail(reason=MARK, strict=True)
def test_a_bootstrap_that_fails_is_reported_and_the_plist_stays(
    ready: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    calls: list[tuple[str, ...]] = []

    def failing(*args: str) -> int:
        calls.append(args)
        return 1 if args[0] == "bootstrap" else 0

    monkeypatch.setattr(launchd, "run_launchctl", failing)
    with pytest.raises(LaunchdError) as raised:
        launchd.install(get_settings())
    assert str(raised.value) == launchd.BOOTSTRAP_MESSAGE
    assert launchd.BOOTSTRAP_MESSAGE == "launchctl could not load local.docket."
    assert agent(tmp_path).exists()
    assert [verb for verb, *_rest in calls] == ["bootout", "bootstrap"]


@pytest.mark.xfail(reason=MARK, strict=True)
def test_a_bootout_that_finds_nothing_loaded_is_not_a_failure(
    ready: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def partly(*args: str) -> int:
        return 1 if args[0] == "bootout" else 0

    monkeypatch.setattr(launchd, "run_launchctl", partly)
    assert launchd.install(get_settings()).plist == agent(tmp_path)


@pytest.mark.xfail(reason=MARK, strict=True)
def test_uninstall_boots_out_and_removes_the_plist(
    ready: Path, launchctl: list[tuple[str, ...]], tmp_path: Path
) -> None:
    launchd.install(get_settings())
    launchctl.clear()
    assert launchd.uninstall() is True
    assert not agent(tmp_path).exists()
    assert launchctl == [("bootout", f"gui/{os.getuid()}/local.docket")]
    assert logs(tmp_path).is_dir()
    assert (tmp_path / "data").is_dir()


@pytest.mark.xfail(reason=MARK, strict=True)
def test_uninstall_without_an_install_is_quiet_and_needs_no_settings(
    launchctl: list[tuple[str, ...]], tmp_path: Path
) -> None:
    assert launchd.uninstall() is False
    assert not agent(tmp_path).exists()
    assert launchctl == [("bootout", f"gui/{os.getuid()}/local.docket")]


@pytest.mark.xfail(reason=MARK, strict=True)
def test_uninstall_after_the_plist_was_deleted_by_hand_still_boots_out(
    ready: Path, launchctl: list[tuple[str, ...]], tmp_path: Path
) -> None:
    launchd.install(get_settings())
    agent(tmp_path).unlink()
    launchctl.clear()
    assert launchd.uninstall() is False
    assert launchctl == [("bootout", f"gui/{os.getuid()}/local.docket")]


@pytest.mark.xfail(reason=MARK, strict=True)
def test_only_bootout_and_bootstrap_are_ever_run(
    ready: Path, launchctl: list[tuple[str, ...]]
) -> None:
    launchd.install(get_settings())
    launchd.uninstall()
    assert {verb for verb, *_rest in launchctl} == {"bootout", "bootstrap"}
    assert launchd.LAUNCHCTL == "/bin/launchctl"
