import os
import plistlib
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from docket import clients, config
from docket.config import Settings
from docket.server import NO_CLIENTS_MESSAGE, ServeError

LABEL = "local.docket"
LAUNCHCTL = "/bin/launchctl"
LAUNCHCTL_SECONDS = 20
TIMED_OUT = 124
THROTTLE_SECONDS = 10
NO_PROGRAM_MESSAGE = "No docket program beside this interpreter."
BOOTSTRAP_MESSAGE = f"launchctl could not load {LABEL}."


class LaunchdError(Exception):
    pass


@dataclass(frozen=True)
class Installed:
    label: str
    plist: Path
    program: Path
    logs: Path


def agent_path() -> Path:
    return Path.home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"


def program_path() -> Path:
    return Path(sys.executable).parent / "docket"


def log_paths(settings: Settings) -> tuple[Path, Path]:
    logs = settings.data_dir / "logs"
    return (logs / "docket.out.log", logs / "docket.err.log")


def domain_target() -> str:
    return f"gui/{os.getuid()}"


def service_target() -> str:
    return f"{domain_target()}/{LABEL}"


def plan(settings: Settings, *, program: Path, zone: str) -> dict[str, object]:
    out, err = log_paths(settings)
    return {
        "Label": LABEL,
        "ProgramArguments": [str(program), "run"],
        "RunAtLoad": True,
        "KeepAlive": True,
        "ThrottleInterval": THROTTLE_SECONDS,
        "WorkingDirectory": str(settings.data_dir),
        "StandardOutPath": str(out),
        "StandardErrorPath": str(err),
        "EnvironmentVariables": {
            "DOCKET_DATA_DIR": str(settings.data_dir),
            "DOCKET_TIME_ZONE": zone,
            "DOCKET_WORK_MINUTES": str(settings.work_minutes),
            "DOCKET_WEB_PORT": str(settings.web_port),
            "DOCKET_MCP_PORT": str(settings.mcp_port),
            "DOCKET_DIGEST_TIME": settings.digest_time.strftime("%H:%M"),
        },
    }


def run_launchctl(*args: str) -> int:
    try:
        completed = subprocess.run(
            [LAUNCHCTL, *args], capture_output=True, check=False, timeout=LAUNCHCTL_SECONDS
        )
    except subprocess.TimeoutExpired:
        return TIMED_OUT
    return completed.returncode


def install(settings: Settings) -> Installed:
    zone = config.home_zone(settings)
    program = program_path()
    if not program.is_file():
        raise LaunchdError(NO_PROGRAM_MESSAGE)
    if not clients.client_tokens():
        raise ServeError(NO_CLIENTS_MESSAGE)

    config.prepare_data_dir(settings)
    out, err = log_paths(settings)
    logs = out.parent
    logs.mkdir(parents=True, exist_ok=True)
    logs.chmod(0o700)
    for log in (out, err):
        log.touch(exist_ok=True)
        log.chmod(0o600)
    plist = agent_path()
    plist.parent.mkdir(parents=True, exist_ok=True)

    plist.write_bytes(plistlib.dumps(plan(settings, program=program, zone=zone)))
    plist.chmod(0o600)

    run_launchctl("bootout", service_target())
    code = run_launchctl("bootstrap", domain_target(), str(plist))
    if code != 0:
        raise LaunchdError(BOOTSTRAP_MESSAGE)
    return Installed(LABEL, plist, program, logs)


def uninstall() -> bool:
    run_launchctl("bootout", service_target())
    plist = agent_path()
    if plist.exists():
        plist.unlink()
        return True
    return False
