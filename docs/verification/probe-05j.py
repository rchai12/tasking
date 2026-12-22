"""Phase 5j probe: `docket install` writes a real launchd agent, without any real launchd.

Independent of the test suite: every check runs the real CLI in its own child process, on its
own temporary HOME and data folder. Nothing here imports `tests/`, touches the network or opens
the owner's data folder, and above all nothing runs the real `launchctl` or writes to the real
`~/Library/LaunchAgents`: each child replaces `launchd.run_launchctl` with a recorder before it
calls the command, and one child replaces `subprocess.run` instead, so the exact command line is
pinned without a process being started. The Keychain is never read either: each child replaces
`clients.get_secret` with a synthetic token, or with one that reports a missing secret.

The written property list is read back with `plistlib` and, when `/usr/bin/plutil` exists, checked
with `plutil -lint`, which only parses a file and speaks to no service.

Run from the repository root:

    .venv/bin/python docs/verification/probe-05j.py

Every line must end in `ok`; the last line must be `FAILURES 0`.
"""

import json
import os
import plistlib
import stat
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
PYTHON = ROOT / ".venv" / "bin" / "python"
PLUTIL = Path("/usr/bin/plutil")
ZONE = "America/New_York"
WAIT = 120
LABEL = "local.docket"
UID = os.getuid()
BOOTOUT = ["bootout", f"gui/{UID}/{LABEL}"]
INSTALLED = "Installed local.docket: docket run starts at login and starts again if it stops."
NOTE = "Tokens are read at startup; run docket install again after docket clients add --replace."
REMOVED = "Removed local.docket: docket run no longer starts at login."
MISSING = "local.docket was not installed."
NO_CLIENTS = "No clients yet: run docket clients add email."
NO_ZONE = "DOCKET_TIME_ZONE is not set"
KEYS = {
    "Label",
    "ProgramArguments",
    "RunAtLoad",
    "KeepAlive",
    "ThrottleInterval",
    "WorkingDirectory",
    "StandardOutPath",
    "StandardErrorPath",
    "EnvironmentVariables",
}

HEAD = '''
import contextlib
import io
import json
import sys

from docket import clients, launchd
from docket.keychain import SecretMissing

CALLS = []


def fake_launchctl(*args):
    """Stands in for /bin/launchctl: records the call and reports success."""
    CALLS.append(list(args))
    return 0


def a_token(name):
    return "synthetic-probe-token"


def no_secret(name):
    raise SecretMissing(name)


launchd.run_launchctl = fake_launchctl
clients.get_secret = a_token if sys.argv[1] == "token" else no_secret


def cli(*words):
    from docket.cli import app

    out, err, code = io.StringIO(), io.StringIO(), 0
    sys.argv = ["docket", *words]
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            app()
        except SystemExit as stop:
            code = stop.code or 0
    return {
        "code": code,
        "out": out.getvalue().splitlines(),
        "err": err.getvalue().splitlines(),
    }
'''

INSTALL_TWICE = HEAD + '''
first = cli("install")
second = cli("install")
print(json.dumps({"first": first, "second": second, "calls": CALLS}))
'''

INSTALL_ONCE = HEAD + '''
print(json.dumps({"first": cli("install"), "calls": CALLS}))
'''

UNINSTALL = HEAD + '''
first = cli("install")
second = cli("uninstall")
third = cli("uninstall")
print(json.dumps({"first": first, "second": second, "third": third, "calls": CALLS}))
'''

PINNED = '''
import json
import os
import subprocess
from types import SimpleNamespace

from docket import launchd

SEEN = []


def fake_run(command, **options):
    """Stands in for subprocess.run: the command line is recorded, never started."""
    SEEN.append([list(command), dict(options)])
    return subprocess.CompletedProcess(command, 0)


# Replace the module, not subprocess.run: if `launchd` bound `run` directly, nothing here could
# hold the real tool back, so the probe reports that instead of running it.
found = {"module": hasattr(launchd, "subprocess"), "uid": os.getuid()}
if found["module"]:
    launchd.subprocess = SimpleNamespace(
        run=fake_run,
        TimeoutExpired=subprocess.TimeoutExpired,
        CompletedProcess=subprocess.CompletedProcess,
    )
    found["code"] = launchd.run_launchctl("bootout", launchd.service_target())
    found["seen"] = SEEN
    found["program"] = launchd.LAUNCHCTL
    found["label"] = launchd.LABEL
print(json.dumps(found))
'''


def child(code: str, mode: str, data: Path, *, zone: bool = True) -> dict:
    """One child process with its own home and data folder and no inherited DOCKET_ variable."""
    env = {
        "PATH": os.environ.get("PATH", ""),
        "HOME": str(data / "home"),
        "TMPDIR": os.environ.get("TMPDIR", "/tmp"),
        "DOCKET_DATA_DIR": str(data / "docket"),
    }
    if zone:
        env["DOCKET_TIME_ZONE"] = ZONE
    done = subprocess.run(
        [str(PYTHON), "-I", "-c", code, mode],
        capture_output=True,
        text=True,
        cwd=ROOT,
        env=env,
        timeout=WAIT,
    )
    if done.returncode != 0:
        raise AssertionError(f"the child failed: {done.returncode} {done.stderr[-400:]}")
    try:
        return json.loads(done.stdout)
    except json.JSONDecodeError:
        raise AssertionError(f"the child said something else: {done.stdout[-400:]}") from None


def agent(data: Path) -> Path:
    return data / "home" / "Library" / "LaunchAgents" / f"{LABEL}.plist"


def logs(data: Path) -> Path:
    return data / "docket" / "logs"


def written(data: Path) -> dict:
    return plistlib.loads(agent(data).read_bytes())


def mode(path: Path) -> int:
    return stat.S_IMODE(path.stat().st_mode)


def lines_of(data: Path) -> list[str]:
    return [
        INSTALLED,
        f"Property list: {agent(data)}",
        f"Logs: {logs(data)}",
        NOTE,
    ]


def bootstrap(data: Path) -> list[str]:
    return ["bootstrap", f"gui/{UID}", str(agent(data))]


def oracle() -> None:
    """The probe's own property-list reading, on a file it wrote itself."""
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "sample.plist"
        sample = {"Label": "synthetic", "KeepAlive": True, "ThrottleInterval": 10}
        path.write_bytes(plistlib.dumps(sample))
        assert plistlib.loads(path.read_bytes()) == sample
        assert path.read_bytes().startswith(b"<?xml")
        path.write_bytes(b"not a property list at all")
        try:
            plistlib.loads(path.read_bytes())
        except Exception:
            return
        raise AssertionError("a malformed property list was accepted")


def installs_once_and_again(data: Path) -> None:
    found = child(INSTALL_TWICE, "token", data)
    first, second = found["first"], found["second"]
    if (first["code"], first["err"]) != (0, []):
        raise AssertionError(f"the first install refused: {first}")
    if first["out"] != lines_of(data):
        raise AssertionError(f"the install said something else: {first['out']}")
    if (second["code"], second["err"]) != (0, []):
        raise AssertionError(f"the second install refused: {second}")
    if found["calls"] != [BOOTOUT, bootstrap(data), BOOTOUT, bootstrap(data)]:
        raise AssertionError(f"the launchctl calls were not bootout then bootstrap: {found}")
    if [path.name for path in agent(data).parent.iterdir()] != [f"{LABEL}.plist"]:
        raise AssertionError(f"not exactly one agent: {list(agent(data).parent.iterdir())}")


def the_plist_tells_launchd_what_to_run(data: Path) -> None:
    child(INSTALL_ONCE, "token", data)
    found = written(data)
    program = PYTHON.parent / "docket"
    if set(found) != KEYS:
        raise AssertionError(f"the plist holds other keys: {sorted(found)}")
    if found["ProgramArguments"] != [str(program), "run"] or not program.is_file():
        raise AssertionError(f"the plist runs something else: {found['ProgramArguments']}")
    if (found["RunAtLoad"], found["KeepAlive"], found["ThrottleInterval"]) != (True, True, 10):
        raise AssertionError(f"the agent would not stay running: {found}")
    if found["WorkingDirectory"] != str(data / "docket"):
        raise AssertionError(f"the working directory is elsewhere: {found['WorkingDirectory']}")
    if (found["StandardOutPath"], found["StandardErrorPath"]) != (
        str(logs(data) / "docket.out.log"),
        str(logs(data) / "docket.err.log"),
    ):
        raise AssertionError(f"the output would go elsewhere: {found}")
    if found["EnvironmentVariables"] != {
        "DOCKET_DATA_DIR": str(data / "docket"),
        "DOCKET_TIME_ZONE": ZONE,
        "DOCKET_WORK_MINUTES": "60",
        "DOCKET_WEB_PORT": "8767",
        "DOCKET_DIGEST_TIME": "07:00",
    }:
        raise AssertionError(f"the settings were not carried: {found['EnvironmentVariables']}")


def the_plist_is_a_valid_property_list(data: Path) -> None:
    child(INSTALL_ONCE, "token", data)
    if not agent(data).read_bytes().startswith(b"<?xml"):
        raise AssertionError("the plist is not XML")
    if PLUTIL.is_file():
        done = subprocess.run(
            [str(PLUTIL), "-lint", str(agent(data))],
            capture_output=True,
            text=True,
            timeout=WAIT,
        )
        if done.returncode != 0 or "OK" not in done.stdout:
            raise AssertionError(f"plutil refused the plist: {done.returncode} {done.stdout}")
    elif set(written(data)) != KEYS:
        raise AssertionError("the plist could not be read back")


def the_files_are_private(data: Path) -> None:
    child(INSTALL_ONCE, "token", data)
    out = logs(data) / "docket.out.log"
    err = logs(data) / "docket.err.log"
    found = (mode(agent(data)), mode(logs(data)), mode(out), mode(err))
    if found != (0o600, 0o700, 0o600, 0o600):
        raise AssertionError(f"something is readable by others: {[oct(part) for part in found]}")
    if mode(data / "docket") != 0o700:
        raise AssertionError(f"the data folder is {oct(mode(data / 'docket'))}")


def refuses_without_a_token(data: Path) -> None:
    found = child(INSTALL_ONCE, "none", data)
    first = found["first"]
    if (first["code"], first["out"], first["err"]) != (1, [], [NO_CLIENTS]):
        raise AssertionError(f"an install without a token was not refused: {first}")
    if agent(data).exists() or found["calls"]:
        raise AssertionError(f"it wrote or loaded something anyway: {found}")


def refuses_without_a_zone(data: Path) -> None:
    found = child(INSTALL_ONCE, "token", data, zone=False)
    first = found["first"]
    if (first["code"], first["out"], first["err"]) != (1, [], [NO_ZONE]):
        raise AssertionError(f"an install without a zone was not refused: {first}")
    if agent(data).exists() or found["calls"] or (data / "docket").exists():
        raise AssertionError(f"it made a folder, a plist or a call anyway: {found}")


def uninstall_removes_then_says_nothing_was_there(data: Path) -> None:
    found = child(UNINSTALL, "token", data)
    second, third = found["second"], found["third"]
    if (second["code"], second["out"], second["err"]) != (0, [REMOVED], []):
        raise AssertionError(f"the uninstall said something else: {second}")
    if (third["code"], third["out"], third["err"]) != (0, [MISSING], []):
        raise AssertionError(f"a second uninstall was not quiet: {third}")
    if agent(data).exists():
        raise AssertionError("the plist is still there")
    if not (logs(data) / "docket.out.log").is_file() or not (data / "docket").is_dir():
        raise AssertionError("the logs or the data folder went with it")
    if found["calls"] != [BOOTOUT, bootstrap(data), BOOTOUT, BOOTOUT]:
        raise AssertionError(f"the uninstall did not boot it out twice: {found['calls']}")


def the_real_launchctl_is_pinned_but_never_run(data: Path) -> None:
    found = child(PINNED, "token", data)
    if not found["module"]:
        raise AssertionError("launchd does not reach subprocess through its module")
    if found["program"] != "/bin/launchctl" or found["label"] != LABEL:
        raise AssertionError(f"the tool or the label moved: {found}")
    if len(found["seen"]) != 1:
        raise AssertionError(f"not exactly one command: {found['seen']}")
    command, options = found["seen"][0]
    if command != ["/bin/launchctl", "bootout", f"gui/{found['uid']}/{LABEL}"]:
        raise AssertionError(f"the command line is not the modern bootout: {command}")
    if options.get("capture_output") is not True or options.get("check") is not False:
        raise AssertionError(f"launchctl's output or its failure is not contained: {options}")
    if not isinstance(options.get("timeout"), (int, float)) or options["timeout"] < 1:
        raise AssertionError(f"a hanging launchctl would never end: {options}")
    if found["code"] != 0:
        raise AssertionError(f"the tool's own code was not returned: {found['code']}")


CHECKS = (
    installs_once_and_again,
    the_plist_tells_launchd_what_to_run,
    the_plist_is_a_valid_property_list,
    the_files_are_private,
    refuses_without_a_token,
    refuses_without_a_zone,
    uninstall_removes_then_says_nothing_was_there,
    the_real_launchctl_is_pinned_but_never_run,
)


def main() -> None:
    oracle()
    print("oracle ok")
    failures = 0
    for check in CHECKS:
        with tempfile.TemporaryDirectory() as folder:
            try:
                check(Path(folder))
            except (AssertionError, subprocess.TimeoutExpired) as error:
                failures += 1
                print(f"FAIL {check.__name__}: {error}")
                continue
        print(f"{check.__name__} ok")
    print(f"FAILURES {failures}")


if __name__ == "__main__":
    if not PYTHON.exists():
        print(f"FAIL setup: no interpreter at {PYTHON}")
        print("FAILURES 1")
        sys.exit(0)
    main()
