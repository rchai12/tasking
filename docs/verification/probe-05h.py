"""Phase 5h probe: `docket status` names the open problems, from real child processes.

Independent of the test suite: every check runs the real CLI in its own process, on its own
data folder, with the real clock. Nothing here imports `tests/`, touches the network, reads
the Keychain or opens the owner's data folder. Problems are planted as stored state (an old
pass time, failure counts, skipped ids, a notice queued an hour ago) and read back from the
command's own stdout.

Run from the repository root:

    .venv/bin/python docs/verification/probe-05h.py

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
HEADING = "Problems:"
WAIT = 120

STOPPED = "- The reminder loop is not running."
REMINDERS = "- Reminders have failed for 30 passes."
DIGEST = "- The digest has failed for 31 passes."
SKIPPED = "- Tasks skipped on a store error: t4, t7."
QUEUED = "- 1 send waiting since "

PLANT = """
import json, sys
from datetime import UTC, datetime, timedelta

from docket import core
from docket.config import get_settings
from docket.deadlines import Deadline
from docket.store import LoopStatus, open_store

spec = json.loads(sys.argv[1])
now = datetime.now(UTC)

with open_store(get_settings()) as store:
    if spec["queued_minutes"] is not None:
        task = core.create_task(
            store,
            title="Synthetic probe notice",
            source="owner",
            deadline=Deadline(now + timedelta(days=2), "UTC", True),
        )
        pending = [r for r in store.reminders(task.id) if r.voided_at is None][0]
        queued_at = now - timedelta(minutes=spec["queued_minutes"])
        if spec["bad_post_time"]:
            cursor = store._connection.execute(
                "INSERT INTO posts (task, key, kind, missed, queued_at) VALUES (?, ?, ?, ?, ?)",
                (int(task.id[1:]), "probe-key", pending.kind, 0, "2026-11-20T16:00:00"),
            )
            store._connection.execute(
                "INSERT INTO post_reminders (post, reminder) VALUES (?, ?)",
                (int(cursor.lastrowid), int(pending.id[1:])),
            )
        else:
            with store.transaction():
                store.queue_post(
                    task.id,
                    (pending.id,),
                    key="probe-key",
                    kind=pending.kind,
                    missed=0,
                    at=queued_at,
                )
    if spec["pass_minutes"] is not None:
        with store.transaction():
            store.save_loop_status(
                LoopStatus(
                    pass_at=now - timedelta(minutes=spec["pass_minutes"]),
                    sent=0,
                    digest=False,
                    reminders_failures=spec["reminders_failures"],
                    digest_failures=spec["digest_failures"],
                    skipped=tuple(spec["skipped"]),
                )
            )
print("planted")
"""

STATUS = """
import sys

from docket.cli import app

sys.argv = ["docket", "status"]
app()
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


def plant(data: Path, **changes: object) -> None:
    spec: dict[str, object] = {
        "pass_minutes": 0,
        "reminders_failures": 0,
        "digest_failures": 0,
        "skipped": [],
        "queued_minutes": None,
        "bad_post_time": False,
    }
    spec.update(changes)
    done = run(PLANT, json.dumps(spec), data)
    if done.returncode != 0 or done.stdout.strip() != "planted":
        raise AssertionError(f"planting failed: {done.returncode} {done.stderr[-400:]}")


def status(data: Path) -> tuple[int, list[str], str]:
    done = run(STATUS, "", data)
    return done.returncode, done.stdout.splitlines(), done.stderr


def block(lines: list[str]) -> list[str]:
    """The problem lines, or [] when the command printed no block."""
    if HEADING not in lines:
        return []
    found = lines[lines.index(HEADING) + 1 :]
    if any(not line.startswith("- ") for line in found) or not found:
        raise AssertionError(f"the block is not a list of problems: {found}")
    return found


def loop_lines(lines: list[str]) -> list[str]:
    return lines if HEADING not in lines else lines[: lines.index(HEADING)]


def oracle() -> None:
    """The probe's own reading of a block, checked on text it did not get from the app."""
    assert block(["Reminder loop: running, last pass x", "Reminders: ok, 0 sent"]) == []
    assert block(["a", HEADING, "- one.", "- two."]) == ["- one.", "- two."]
    assert loop_lines(["a", "b", HEADING, "- one."]) == ["a", "b"]
    assert loop_lines(["a", "b"]) == ["a", "b"]
    for bad in ([HEADING], [HEADING, "two."]):
        try:
            block(bad)
        except AssertionError:
            continue
        raise AssertionError(f"a malformed block was accepted: {bad}")


def healthy(data: Path) -> None:
    plant(data)
    code, lines, err = status(data)
    if (code, block(lines), err) != (0, [], ""):
        raise AssertionError(f"a fresh pass printed problems: {code} {lines} {err!r}")
    if len(loop_lines(lines)) != 3 or not lines[0].startswith("Reminder loop: running,"):
        raise AssertionError(f"the stored row was not printed as before: {lines}")


def stopped(data: Path) -> None:
    plant(data, pass_minutes=60)
    code, lines, err = status(data)
    if (code, block(lines), err) != (0, [STOPPED], ""):
        raise AssertionError(f"a stale pass was not reported: {code} {lines} {err!r}")
    if not lines[0].startswith("Reminder loop: not running,"):
        raise AssertionError(f"the loop line still says running: {lines[0]}")


def threshold(data: Path) -> None:
    plant(data, reminders_failures=29)
    code, lines, _ = status(data)
    if (code, block(lines)) != (0, []):
        raise AssertionError(f"29 failing passes were already a problem: {lines}")
    plant(data, reminders_failures=30)
    code, lines, _ = status(data)
    if (code, block(lines)) != (0, [REMINDERS]):
        raise AssertionError(f"30 failing passes were not a problem: {lines}")


def queued(data: Path) -> None:
    plant(data, queued_minutes=60)
    code, lines, err = status(data)
    found = block(lines)
    if (code, err, len(found)) != (0, "", 1) or not found[0].startswith(QUEUED):
        raise AssertionError(f"a notice queued an hour ago was not reported: {lines} {err!r}")


def fresh_queue(data: Path) -> None:
    plant(data, queued_minutes=1)
    code, lines, _ = status(data)
    if (code, block(lines)) != (0, []):
        raise AssertionError(f"a notice queued a minute ago was already a problem: {lines}")


def every_problem(data: Path) -> None:
    plant(
        data,
        pass_minutes=60,
        reminders_failures=30,
        digest_failures=31,
        skipped=["t4", "t7"],
        queued_minutes=60,
    )
    code, lines, err = status(data)
    found = block(lines)
    starts = [STOPPED, REMINDERS, DIGEST, SKIPPED, QUEUED]
    if (code, err, len(found)) != (0, "", 5):
        raise AssertionError(f"five problems were not reported: {code} {lines} {err!r}")
    for line, start in zip(found, starts, strict=True):
        if not line.startswith(start):
            raise AssertionError(f"the problems are out of order: {found}")


def bad_row(data: Path) -> None:
    plant(data, queued_minutes=60, bad_post_time=True)
    code, lines, err = status(data)
    if (code, lines) != (1, []) or "Traceback" in err:
        raise AssertionError(f"a bad stored post time was not refused: {code} {lines} {err!r}")
    if err.strip() != "invalid stored post time: p1":
        raise AssertionError(f"the refusal named more than the row: {err!r}")


CHECKS = (healthy, stopped, threshold, queued, fresh_queue, every_problem, bad_row)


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
