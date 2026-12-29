"""Phase 7a from outside pytest: the migration and the queue's whole life.

1. A database is built and filled through the public store API, then put back to version 8 by
   dropping the two new tables and resetting `PRAGMA user_version`. Reopening it must run migration
   9 again, bring both tables back, and leave every existing row exactly as it was. That is the
   check that matters most in this phase: every database that already exists has to survive it.
2. One queue row is driven through its whole life in a child process: queued, superseded by a
   different desired state, claimed, failed, claimed again and settled. The row must keep its
   number, its event id and its first `queued_at`, count one attempt, and leave behind one link and
   an empty queue.

Nothing here computes what an event should be: the planner is 7b's, and so is the third child this
probe carried before the owner's trim of 2026-12-29.

Everything runs in temporary folders, in child processes, with no network, no Keychain and no real
data. Run from the repository root:
.venv/bin/python docs/verification/probe-07a.py
"""

import json
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[2]
WAIT = 120.0
ZONE = "America/New_York"
CALENDAR = "synthetic-tasks@group.calendar.example"
EVENT = "0123456789abcdef0123456789abcdef"
OTHER = "fedcba9876543210fedcba9876543210"
T0 = "2026-12-29T15:00:00+00:00"
T1 = "2026-12-29T15:10:00+00:00"
T2 = "2026-12-29T15:20:00+00:00"
START = "2026-12-31T14:00:00+00:00"
END = "2026-12-31T14:30:00+00:00"
TITLE = "Synthetic probe task"
SECOND = "Synthetic probe task, revised"

# Each child is assembled by concatenation, never by str.format, because the bodies below are full
# of JSON braces. It runs under one source tree, takes the database path as its second argument,
# and prints one JSON line.
PRELUDE = """
import json, sqlite3, sys
from datetime import date, datetime
from pathlib import Path
sys.path[:0] = [sys.argv[1]]
from docket.store import Store

PATH = Path(sys.argv[2])
"""
CONSTANTS = f"""
T0 = datetime.fromisoformat({T0!r})
T1 = datetime.fromisoformat({T1!r})
T2 = datetime.fromisoformat({T2!r})
START = datetime.fromisoformat({START!r})
END = datetime.fromisoformat({END!r})
TITLE = {TITLE!r}
SECOND = {SECOND!r}
ZONE = {ZONE!r}
EVENT = {EVENT!r}
OTHER = {OTHER!r}
CALENDAR = {CALENDAR!r}
"""
TASK = """
def task_of(opened):
    with opened.transaction():
        return opened.insert_task(
            title=TITLE,
            state="open",
            deadline=None,
            work=None,
            source="owner",
            provider=None,
            message_id=None,
            link=None,
            at=T0,
        )
"""
UPGRADE = """
with Store(PATH) as opened:
    task = task_of(opened)
    before = [tuple(row) for row in opened._connection.execute("SELECT * FROM tasks")]

db = sqlite3.connect(PATH, isolation_level=None)
db.execute("DROP TABLE calendar_queue")
db.execute("DROP TABLE calendar_links")
db.execute("PRAGMA user_version = 8")
db.close()

with Store(PATH) as opened:
    connection = opened._connection
    version = connection.execute("PRAGMA user_version").fetchone()[0]
    names = connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()
    after = [tuple(row) for row in connection.execute("SELECT * FROM tasks")]

print(
    json.dumps(
        {
            "task": task.id,
            "version": version,
            "tables": sorted(row[0] for row in names),
            "unchanged": before == after,
            "rows": len(after),
        }
    ),
    flush=True,
)
"""
LIFE = """
with Store(PATH) as opened:
    task = task_of(opened)
    with opened.transaction():
        first = opened.queue_calendar_write(
            task.id,
            kind="deadline",
            action="insert",
            event_id=EVENT,
            title=TITLE,
            zone=ZONE,
            day=date(2026, 12, 31),
            start_at=None,
            end_at=None,
            at=T0,
        )
    with opened.transaction():
        second = opened.queue_calendar_write(
            task.id,
            kind="deadline",
            action="patch",
            event_id=OTHER,
            title=SECOND,
            zone=ZONE,
            day=None,
            start_at=START,
            end_at=END,
            at=T1,
        )
    with opened.transaction():
        claimed = opened.claim_calendar_writes(at=T1, stale_before=T0)
    with opened.transaction():
        opened.fail_calendar_write(claimed[0].id, claimed_at=T1, next_try_at=T1)
    with opened.transaction():
        again = opened.claim_calendar_writes(at=T2, stale_before=T2)
    with opened.transaction():
        opened.settle_calendar_write(again[0].id, calendar_id=CALENDAR, at=T2)
    links = opened.calendar_links(task.id)
    left = opened.calendar_writes()

link = links[0]
print(
    json.dumps(
        {
            "first": first.id,
            "second": second.id,
            "event_id": second.event_id,
            "queued_at": second.queued_at.isoformat(),
            "claimed": [row.id for row in claimed],
            "attempts": again[0].attempts,
            "link": [
                link.task_id,
                link.kind,
                link.event_id,
                link.calendar_id,
                link.title,
                link.zone,
                None if link.day is None else link.day.isoformat(),
                None if link.start_at is None else link.start_at.isoformat(),
                None if link.end_at is None else link.end_at.isoformat(),
                link.written_at.isoformat(),
            ],
            "links": len(links),
            "left": len(left),
        }
    ),
    flush=True,
)
"""


def clean(directory: Path) -> dict[str, str]:
    """The owner's environment with every DOCKET_ setting dropped and a temporary data folder."""
    environment = {key: value for key, value in os.environ.items() if not key.startswith("DOCKET_")}
    environment["DOCKET_DATA_DIR"] = str(directory / "data")
    environment["DOCKET_TIME_ZONE"] = ZONE
    return environment


def child(source: str, directory: Path) -> dict:
    done = subprocess.run(
        [sys.executable, "-c", source, str(ROOT / "src"), str(directory / "docket.sqlite3")],
        capture_output=True,
        text=True,
        timeout=WAIT,
        env=clean(directory),
        cwd=directory,
    )
    if done.returncode != 0:
        raise AssertionError(f"the child exited {done.returncode}, stderr {done.stderr.strip()!r}")
    return json.loads(done.stdout.splitlines()[-1])


def a_populated_database_upgrades(directory: Path) -> None:
    answer = child(PRELUDE + CONSTANTS + TASK + UPGRADE, directory)
    if answer["version"] != 9:
        raise AssertionError(f"the reopened database is at version {answer['version']}")
    missing = [name for name in ("calendar_links", "calendar_queue") if name not in answer["tables"]]
    if missing:
        raise AssertionError(f"migration 9 did not bring back {missing}")
    if not answer["unchanged"] or answer["rows"] != 1:
        raise AssertionError(f"the task rows did not survive: {answer}")
    if answer["task"] != "t1":
        raise AssertionError(f"the task is {answer['task']!r}")


def one_write_lives_its_whole_life(directory: Path) -> None:
    answer = child(PRELUDE + CONSTANTS + TASK + LIFE, directory)
    if (answer["first"], answer["second"]) != ("c1", "c1"):
        raise AssertionError(f"superseding made a second row: {answer['first']}, {answer['second']}")
    if answer["event_id"] != EVENT:
        raise AssertionError(f"the event id moved to {answer['event_id']!r}")
    if answer["queued_at"] != T0:
        raise AssertionError(f"the first queueing time moved to {answer['queued_at']}")
    if answer["claimed"] != ["c1"]:
        raise AssertionError(f"the claim returned {answer['claimed']}")
    if answer["attempts"] != 1:
        raise AssertionError(f"the failed attempt was counted {answer['attempts']} times")
    expected = [
        "t1",
        "deadline",
        EVENT,
        CALENDAR,
        SECOND,
        ZONE,
        None,
        START,
        END,
        T2,
    ]
    if answer["link"] != expected:
        raise AssertionError(f"the link reads {answer['link']}")
    if (answer["links"], answer["left"]) != (1, 0):
        raise AssertionError(f"{answer['links']} links and {answer['left']} rows were left")


def main() -> None:
    failures = 0
    checks = (
        ("a populated database upgrades", a_populated_database_upgrades, "version 9, rows intact"),
        ("one write lives its whole life", one_write_lives_its_whole_life, "one row, one link"),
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
