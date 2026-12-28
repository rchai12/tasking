"""Phase 4e, checked from outside pytest: the three strings the phase rewords, read back from the
places a client and the owner actually meet them.

1. `.venv/bin/docket mcp serve --help`, run as a real process, prints the new help line and no
   retired client's name.
2. A child process builds the real MCP server over a temporary data folder and prints the
   `instructions` the SDK will hand to a client. They must name Hermes, name every one of the
   thirteen tools, and carry no "Conductor"; the built server's copy must be the module's own
   constant, not a duplicate.
3. The package's own text is scanned for the retired name, independently of
   `tests/unit/test_retired_names.py`, and the server module's docstring must no longer be the
   Phase 6a one.

Nothing here is a behaviour test: 4e changes no behaviour, and the probe deliberately checks only
what a wording change can break. It uses a temporary folder and an in-memory keychain in the child,
touches no network, no real Keychain and no real data. Run from the repository root:
.venv/bin/python docs/verification/probe-04e.py
"""

import json
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
DOCKET = ROOT / ".venv" / "bin" / "docket"
WAIT = 60.0
HELP = "Serve the same tools as the HTTP listener over stdio; no client uses it today."
RETIRED = "conductor"
OLD_DOC = "read tools over stdio"
THIRTEEN = (
    "acknowledge",
    "cancel_task",
    "change_deadline",
    "claim_sends",
    "complete_task",
    "create_task",
    "get_status",
    "get_task",
    "list_sends",
    "list_tasks",
    "plan_work_time",
    "report_failed",
    "snooze_task",
)
# Runs in its own process under one source tree, with an in-memory keychain installed before any
# docket import, so a real Keychain is never reached even if some later phase makes the server read
# one. It prints the built server's name and instructions, and the module's own constant.
CHILD = r"""
import json, sys
sys.path[:0] = [sys.argv[1]]
import keyring.core
from keyring.backend import KeyringBackend
from keyring.errors import KeyringError

class Keychain(KeyringBackend):
    priority = 0
    def get_password(self, service, username):
        raise KeyringError("no keychain in the probe")
    def set_password(self, service, username, password):
        raise KeyringError("no keychain in the probe")
    def delete_password(self, service, username):
        raise KeyringError("no keychain in the probe")

keyring.core.set_keyring(Keychain())

from docket import config
from docket.mcp_server import server

built = server.build_server(config.get_settings())
print(
    json.dumps(
        {
            "name": built.name,
            "instructions": built.instructions,
            "constant": server.INSTRUCTIONS,
            "doc": server.__doc__ or "",
        }
    ),
    flush=True,
)
"""


def flat(text: str) -> str:
    """Rendered help as one line: panel borders dropped, every run of whitespace one space."""
    return " ".join(text.replace("│", " ").split())


def clean(directory: Path) -> dict[str, str]:
    """The owner's environment with every DOCKET_ setting dropped and the probe's two put back.

    Nothing the probe runs may read or create the real data folder, even if some command grows a
    callback that touches settings before `--help` returns.
    """
    environment = {key: value for key, value in os.environ.items() if not key.startswith("DOCKET_")}
    environment["DOCKET_DATA_DIR"] = str(directory / "data")
    environment["DOCKET_TIME_ZONE"] = "America/New_York"
    return environment


def the_help_line(directory: Path) -> None:
    if not DOCKET.exists():
        raise AssertionError(f"{DOCKET} does not exist; install the project into .venv first")
    done = subprocess.run(
        [str(DOCKET), "mcp", "serve", "--help"],
        capture_output=True,
        text=True,
        timeout=WAIT,
        env=clean(directory),
        cwd=directory,
    )
    if done.returncode != 0:
        raise AssertionError(f"exit {done.returncode}, stderr {done.stderr.strip()!r}")
    shown = flat(done.stdout)
    if HELP not in shown:
        raise AssertionError(f"help does not contain the new line; it reads {shown!r}")
    if RETIRED in shown.lower():
        raise AssertionError(f"help still names the retired client: {shown!r}")


def the_servers_instructions(directory: Path) -> None:
    done = subprocess.run(
        [sys.executable, "-c", CHILD, str(ROOT / "src")],
        capture_output=True,
        text=True,
        timeout=WAIT,
        env=clean(directory),
        cwd=directory,
    )
    if done.returncode != 0:
        raise AssertionError(f"the child exited {done.returncode}, stderr {done.stderr.strip()!r}")
    answer = json.loads(done.stdout.splitlines()[-1])
    text = answer["instructions"]
    if answer["name"] != "docket":
        raise AssertionError(f"the server is named {answer['name']!r}")
    if text != answer["constant"]:
        raise AssertionError("the built server carries a copy, not the module's INSTRUCTIONS")
    if "Hermes" not in text:
        raise AssertionError(f"the instructions do not name Hermes: {text!r}")
    if RETIRED in text.lower():
        raise AssertionError(f"the instructions still name the retired client: {text!r}")
    missing = [name for name in THIRTEEN if name not in text]
    if missing:
        raise AssertionError(f"the instructions leave out {missing}")
    if OLD_DOC in answer["doc"]:
        raise AssertionError(f"the module docstring is still the Phase 6a one: {answer['doc']!r}")


def the_packages_own_text(directory: Path) -> None:
    found = [
        f"{path.relative_to(ROOT)}:{number}"
        for path in sorted((ROOT / "src").rglob("*.py"))
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1)
        if RETIRED in line.lower()
    ]
    if found:
        raise AssertionError(f"the retired client is still named at {found}")


def main() -> None:
    failures = 0
    checks = (
        ("the stdio help line", the_help_line, "the new help line, no retired client"),
        ("the server's instructions", the_servers_instructions, "Hermes and all thirteen tools"),
        ("the package's own text", the_packages_own_text, "no 'conductor' under src/"),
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
