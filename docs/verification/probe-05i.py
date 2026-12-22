"""Phase 5i probe: `docket prune` removes only what is past its year, from real child processes.

Independent of the test suite: every check runs the real CLI in its own process, on its own
data folder, with the real clock. Nothing here imports `tests/`, touches the network, reads
the Keychain or opens the owner's data folder. Tasks are planted as stored state (a state and
an age in days), read back with a plain `sqlite3` connection, and the command's own stdout is
the only thing trusted for what it did.

Run from the repository root:

    .venv/bin/python docs/verification/probe-05i.py

Every line must end in `ok`; the last line must be `FAILURES 0`.
"""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
PYTHON = ROOT / ".venv" / "bin" / "python"
ZONE = "America/New_York"
SKIPPED = "Skipped tasks: "
WAIT = 120

PLANT = """
import json, sys
from datetime import UTC, datetime, timedelta

from docket.config import get_settings
from docket.store import open_store

spec = json.loads(sys.argv[1])
at = datetime.now(UTC) - timedelta(days=spec["days_ago"])

with open_store(get_settings()) as store:
    with store.transaction():
        task = store.insert_task(
            title="Synthetic probe task",
            state=spec["state"],
            deadline=None,
            work=None,
            source="owner",
            provider=None,
            message_id=None,
            link=None,
            at=at,
        )
        link = store.insert_link(
            task.id,
            provider="gmail",
            message_id="probe/" + task.id,
            link="https://mail.example/" + task.id,
            at=at,
        )
        store.insert_request_key(
            client="email",
            key="probe-" + task.id,
            request={},
            task_id=task.id,
            link_id=link.id,
            at=at,
        )
    if spec["bad"]:
        store._connection.execute(
            "UPDATE tasks SET updated_at = 'synthetic-invalid' WHERE number = ?",
            (int(task.id[1:]),),
        )
print(task.id)
"""

EXTRA = """
from datetime import UTC, datetime, timedelta

from docket import core
from docket.config import get_settings
from docket.deadlines import Deadline
from docket.store import open_store

with open_store(get_settings()) as store:
    core.create_task(
        store,
        title="Synthetic probe notice",
        source="owner",
        deadline=Deadline(datetime.now(UTC) + timedelta(days=2), "UTC", True),
    )
print("made")
"""

PRUNE = """
import sys

from docket.cli import app

sys.argv = ["docket", "prune"]
app()
"""

READ = """
import json, sqlite3, sys

db = sqlite3.connect(sys.argv[1])
db.row_factory = sqlite3.Row
counts = {
    name: db.execute("SELECT count(*) FROM " + name).fetchone()[0]
    for name in ("tasks", "audit_log", "links", "request_keys", "prune_runs")
}
counts["runs"] = [dict(row) for row in db.execute("SELECT * FROM prune_runs ORDER BY day")]
print(json.dumps(counts))
"""

REFUSED = """
import json, sqlite3, sys

db = sqlite3.connect(sys.argv[1], isolation_level=None)
db.execute("PRAGMA foreign_keys = ON")
refused = {}
for name, statement in (
    ("tasks", "DELETE FROM tasks"),
    ("audit_log", "DELETE FROM audit_log"),
    ("reminders", "DELETE FROM reminders"),
    ("prune_runs", "DELETE FROM prune_runs"),
    ("second_run", "INSERT INTO prune_runs (day, at, links, keys) SELECT day, at, 0, 0 "
                   "FROM prune_runs LIMIT 1"),
):
    try:
        db.execute(statement)
    except sqlite3.IntegrityError as error:
        refused[name] = str(error)
    else:
        refused[name] = "ACCEPTED"
print(json.dumps(refused))
"""


def run(code: str, argument: str, data: Path) -> subprocess.CompletedProcess:
    """One child process with its own data folder and no inherited DOCKET_ variable."""
    env = {
        "PATH": os.environ.get("PATH", ""),
        "HOME": str(data / "home"),
        "TMPDIR": os.environ.get("TMPDIR", "/tmp"),
        "DOCKET_DATA_DIR": str(data / "docket"),
        "DOCKET_TIME_ZONE": ZONE,
    }
    return subprocess.run(
        [str(PYTHON), "-I", "-c", code, argument],
        capture_output=True,
        text=True,
        cwd=ROOT,
        env=env,
        timeout=WAIT,
    )


def database(data: Path) -> str:
    return str(data / "docket" / "docket.sqlite3")


def plant(data: Path, *, state: str = "done", days_ago: int = 730, bad: bool = False) -> str:
    spec = {"state": state, "days_ago": days_ago, "bad": bad}
    done = run(PLANT, json.dumps(spec), data)
    if done.returncode != 0 or not done.stdout.strip().startswith("t"):
        raise AssertionError(f"planting failed: {done.returncode} {done.stderr[-400:]}")
    return done.stdout.strip()


def extra_task(data: Path) -> None:
    """One task made the ordinary way, so audit and reminder rows exist to try to delete."""
    done = run(EXTRA, "", data)
    if done.returncode != 0 or done.stdout.strip() != "made":
        raise AssertionError(f"the extra task failed: {done.returncode} {done.stderr[-400:]}")


def prune(data: Path) -> tuple[int, list[str], str]:
    done = run(PRUNE, "", data)
    return done.returncode, done.stdout.splitlines(), done.stderr


def read(data: Path) -> dict:
    done = run(READ, database(data), data)
    if done.returncode != 0:
        raise AssertionError(f"reading failed: {done.returncode} {done.stderr[-400:]}")
    return json.loads(done.stdout)


def refused(data: Path) -> dict:
    done = run(REFUSED, database(data), data)
    if done.returncode != 0:
        raise AssertionError(f"the refusal check failed: {done.returncode} {done.stderr[-400:]}")
    return json.loads(done.stdout)


def counted(line: str) -> tuple[int, int]:
    """The two counts in `Pruned N link(s) and M retry key(s).`, from the line itself."""
    words = line.rstrip(".").split()
    if len(words) != 7 or words[0] != "Pruned" or words[3] != "and":
        raise AssertionError(f"not a summary line: {line!r}")
    if words[2] not in ("link", "links") or words[5] != "retry" or words[6] not in ("key", "keys"):
        raise AssertionError(f"not a summary line: {line!r}")
    return int(words[1]), int(words[4])


def oracle() -> None:
    """The probe's own reading of the summary line, on text it did not get from the app."""
    assert counted("Pruned 0 links and 0 retry keys.") == (0, 0)
    assert counted("Pruned 1 link and 1 retry key.") == (1, 1)
    assert counted("Pruned 12 links and 3 retry keys.") == (12, 3)
    for bad in ("Pruned one link and 1 retry key.", "Pruned 1 task and 1 retry key.", "Pruned."):
        try:
            counted(bad)
        except (AssertionError, ValueError):
            continue
        raise AssertionError(f"a malformed line was accepted: {bad}")


def prunes_the_old(data: Path) -> None:
    task_id = plant(data)
    before = read(data)
    code, lines, err = prune(data)
    after = read(data)
    if (code, len(lines), err) != (0, 1, "") or counted(lines[0]) != (1, 1):
        raise AssertionError(f"an old task was not pruned: {code} {lines} {err!r}")
    if (after["links"], after["request_keys"]) != (0, 0):
        raise AssertionError(f"the link or the key is still there: {after}")
    if (after["tasks"], after["audit_log"]) != (before["tasks"], before["audit_log"]):
        raise AssertionError(f"a task or audit row was removed: {before} {after}")
    if [(entry["links"], entry["keys"]) for entry in after["runs"]] != [(1, 1)]:
        raise AssertionError(f"the run was not recorded once: {after['runs']}")
    if task_id != "t1":
        raise AssertionError(f"the planted task is not t1: {task_id}")


def keeps_the_recent(data: Path) -> None:
    plant(data, days_ago=7)
    code, lines, _ = prune(data)
    after = read(data)
    if (code, counted(lines[0])) != (0, (0, 0)) or len(lines) != 1:
        raise AssertionError(f"a task ended last week was pruned: {code} {lines}")
    if (after["links"], after["request_keys"]) != (1, 1):
        raise AssertionError(f"its rows were removed anyway: {after}")


def keeps_the_open(data: Path) -> None:
    plant(data, state="open")
    code, lines, _ = prune(data)
    after = read(data)
    if (code, counted(lines[0])) != (0, (0, 0)):
        raise AssertionError(f"an open task was pruned: {code} {lines}")
    if (after["links"], after["request_keys"]) != (1, 1):
        raise AssertionError(f"an open task lost its rows: {after}")


def nothing_else_can_go(data: Path) -> None:
    plant(data)
    extra_task(data)
    prune(data)
    found = refused(data)
    for name in ("tasks", "audit_log", "reminders", "prune_runs", "second_run"):
        if found[name] == "ACCEPTED":
            raise AssertionError(f"the database accepted {name}: {found}")
    if "prune runs are never removed" not in found["prune_runs"]:
        raise AssertionError(f"the prune trigger said something else: {found['prune_runs']!r}")


def twice_in_a_day(data: Path) -> None:
    plant(data)
    first = prune(data)
    plant(data)
    code, lines, err = prune(data)
    after = read(data)
    if (first[0], counted(first[1][0])) != (0, (1, 1)):
        raise AssertionError(f"the first run did not prune: {first}")
    if (code, len(lines), err) != (0, 1, "") or counted(lines[0]) != (1, 1):
        raise AssertionError(f"a second run by hand pruned nothing: {code} {lines} {err!r}")
    if [(entry["links"], entry["keys"]) for entry in after["runs"]] != [(2, 2)]:
        raise AssertionError(f"the day's row did not add up: {after['runs']}")


def skips_the_bad_row(data: Path) -> None:
    plant(data)
    bad = plant(data, bad=True)
    code, lines, err = prune(data)
    after = read(data)
    if (code, len(lines), err) != (0, 2, "") or counted(lines[0]) != (1, 1):
        raise AssertionError(f"a corrupt row was not survived: {code} {lines} {err!r}")
    if lines[1] != SKIPPED + bad:
        raise AssertionError(f"the skipped task was not named: {lines[1]!r}")
    if (after["links"], after["request_keys"]) != (1, 1):
        raise AssertionError(f"the wrong number of rows was left: {after}")


CHECKS = (
    prunes_the_old,
    keeps_the_recent,
    keeps_the_open,
    nothing_else_can_go,
    twice_in_a_day,
    skips_the_bad_row,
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
