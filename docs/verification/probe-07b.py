"""Phase 7b from outside pytest: the pure calendar planner.

The oracle checks the worked instants with the standard library alone: the local date of an
all-day event, the thirty-minute deadline span, the ninety-minute work span, the
daylight-saving date that is still the previous evening in America/New_York, and the instant
that is still the 20th in America/Chicago and already the 21st in America/New_York.

The planner checks then ask `plan_events` and `plan_operations` for those same values, plus a
done title, a cancelled task, a Chicago all-day date, a Chicago timed deadline zone, an
insert, a match, a patch, a delete, a matching work link and a differing work link. Nothing
here queues a write, opens a store, or speaks to Google.

On today's code the planner module is missing, so each planner check prints FAIL and the run
ends with a positive FAILURES count. The oracle still prints ok.

Run from the repository root:
.venv/bin/python docs/verification/probe-07b.py
"""

import sys
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
ZONE = "America/New_York"
TITLE = "Synthetic calendar task"
DONE_TITLE = "Done: Synthetic calendar task"
DAY = date(2026, 11, 20)
DST_DAY = date(2026, 3, 7)
DEADLINE_AT = datetime(2026, 11, 20, 22, 0, tzinfo=UTC)
DEADLINE_END = datetime(2026, 11, 20, 22, 30, tzinfo=UTC)
LATE_SAME_DAY = datetime(2026, 11, 21, 2, 0, tzinfo=UTC)
DST_AT = datetime(2026, 3, 8, 4, 30, tzinfo=UTC)
WORK_AT = datetime(2026, 11, 20, 14, 0, tzinfo=UTC)
WORK_END = datetime(2026, 11, 20, 15, 30, tzinfo=UTC)
CHICAGO_SPLIT = datetime(2026, 11, 21, 5, 0, tzinfo=UTC)
CHICAGO_DAY = date(2026, 11, 20)
NY_SPLIT_DAY = date(2026, 11, 21)


@dataclass(frozen=True)
class FakeTask:
    state: str
    title: str
    deadline: object
    work: object


@dataclass(frozen=True)
class FakeLink:
    kind: str
    title: str
    zone: str
    day: date | None
    start: datetime | None
    end: datetime | None


def oracle() -> None:
    zone = ZoneInfo(ZONE)
    assert DEADLINE_AT.astimezone(zone).date() == DAY
    assert LATE_SAME_DAY.astimezone(zone).date() == DAY
    assert LATE_SAME_DAY.date() == date(2026, 11, 21)
    assert DST_AT.astimezone(zone).date() == DST_DAY
    assert DST_AT.date() == date(2026, 3, 8)
    assert DEADLINE_AT + timedelta(minutes=30) == DEADLINE_END
    assert WORK_AT + timedelta(minutes=90) == WORK_END
    assert DONE_TITLE == "Done: " + TITLE
    chicago = ZoneInfo("America/Chicago")
    assert CHICAGO_SPLIT.astimezone(chicago).date() == CHICAGO_DAY
    assert CHICAGO_SPLIT.astimezone(zone).date() == NY_SPLIT_DAY


def _planner():
    sys.path.insert(0, str(ROOT / "src"))
    from docket import calendar_plan
    from docket.deadlines import Deadline, WorkTime

    return calendar_plan, Deadline, WorkTime


def events_follow_the_task() -> None:
    plan, Deadline, WorkTime = _planner()
    date_only = Deadline(DEADLINE_AT, ZONE, False)
    timed = Deadline(DEADLINE_AT, "America/Chicago", True)
    work = WorkTime(WORK_AT, 90, ZONE)
    open_both = FakeTask("open", TITLE, date_only, work)
    events = plan.plan_events(open_both)
    if [row.kind for row in events] != ["deadline", "work"]:
        raise AssertionError(f"kinds were {[row.kind for row in events]}")
    if (events[0].day, events[0].start, events[0].end) != (DAY, None, None):
        raise AssertionError(f"all-day event was {events[0]}")
    if (events[1].start, events[1].end) != (WORK_AT, WORK_END):
        raise AssertionError(f"work event was {events[1]}")
    timed_events = plan.plan_events(FakeTask("open", TITLE, timed, None))
    if (
        timed_events[0].start,
        timed_events[0].end,
        timed_events[0].day,
        timed_events[0].zone,
    ) != (DEADLINE_AT, DEADLINE_END, None, "America/Chicago"):
        raise AssertionError(f"timed deadline was {timed_events[0]}")
    late = plan.plan_events(FakeTask("open", TITLE, Deadline(LATE_SAME_DAY, ZONE, False), None))
    if late[0].day != DAY:
        raise AssertionError(f"late instant dated {late[0].day}")
    dst = plan.plan_events(FakeTask("open", TITLE, Deadline(DST_AT, ZONE, False), None))
    if dst[0].day != DST_DAY:
        raise AssertionError(f"DST instant dated {dst[0].day}")
    done = plan.plan_events(FakeTask("done", TITLE, date_only, None))
    if done[0].title != DONE_TITLE:
        raise AssertionError(f"done title was {done[0].title!r}")
    if plan.plan_events(FakeTask("cancelled", TITLE, date_only, work)) != ():
        raise AssertionError("a cancelled task still wanted an event")
    if plan.plan_events(FakeTask("in_progress", TITLE, date_only, work)) != events:
        raise AssertionError("in_progress planned differently from open")
    chicago = plan.plan_events(
        FakeTask("open", TITLE, Deadline(CHICAGO_SPLIT, "America/Chicago", False), None)
    )
    if (chicago[0].zone, chicago[0].day) != ("America/Chicago", CHICAGO_DAY):
        raise AssertionError(f"Chicago all-day event was {chicago[0]}")
    if chicago[0].day == NY_SPLIT_DAY:
        raise AssertionError("Chicago all-day date followed America/New_York")
    mixed = plan.plan_events(
        FakeTask("open", TITLE, date_only, WorkTime(WORK_AT, 90, "America/Chicago"))
    )
    if (mixed[0].zone, mixed[1].zone) != (ZONE, "America/Chicago"):
        raise AssertionError(f"mixed zones were {mixed[0].zone!r}, {mixed[1].zone!r}")


def operations_close_the_gap() -> None:
    plan, Deadline, WorkTime = _planner()
    date_only = Deadline(DEADLINE_AT, ZONE, False)
    task = FakeTask("open", TITLE, date_only, None)
    desired = plan.plan_events(task)[0]
    inserted = plan.plan_operations(task, ())
    if [(row.action, row.kind, row.event) for row in inserted] != [("insert", "deadline", desired)]:
        raise AssertionError(f"insert planned {inserted}")
    matched = FakeLink(
        desired.kind,
        desired.title,
        desired.zone,
        desired.day,
        desired.start,
        desired.end,
    )
    if plan.plan_operations(task, (matched,)) != ():
        raise AssertionError("a matching link still planned an operation")
    stale = FakeLink("deadline", "Other synthetic title", ZONE, DAY, None, None)
    patched = plan.plan_operations(task, (stale,))
    if [(row.action, row.kind) for row in patched] != [("patch", "deadline")]:
        raise AssertionError(f"patch planned {patched}")
    cancelled = FakeTask("cancelled", TITLE, date_only, None)
    deleted = plan.plan_operations(cancelled, (matched,))
    if [(row.action, row.kind, row.event) for row in deleted] != [("delete", "deadline", None)]:
        raise AssertionError(f"delete planned {deleted}")
    if plan.plan_operations(task, (stale, matched)) != ():
        raise AssertionError("the last of two links of one kind was not the match")
    later = plan.plan_operations(task, (matched, stale))
    if [(row.action, row.kind) for row in later] != [("patch", "deadline")]:
        raise AssertionError(f"the last differing link planned {later}")
    work = WorkTime(WORK_AT, 90, ZONE)
    work_task = FakeTask("open", TITLE, None, work)
    work_desired = plan.plan_events(work_task)[0]
    work_matched = FakeLink(
        work_desired.kind,
        work_desired.title,
        work_desired.zone,
        work_desired.day,
        work_desired.start,
        work_desired.end,
    )
    if plan.plan_operations(work_task, (work_matched,)) != ():
        raise AssertionError("a matching work link still planned an operation")
    work_stale = FakeLink("work", "Other synthetic title", ZONE, None, WORK_AT, WORK_END)
    work_patched = plan.plan_operations(work_task, (work_stale,))
    if [(row.action, row.kind) for row in work_patched] != [("patch", "work")]:
        raise AssertionError(f"work patch planned {work_patched}")


def main() -> None:
    oracle()
    print("literal and DST oracle ok")
    if "--oracle-only" in sys.argv:
        print("FAILURES 0")
        return
    failures = 0
    checks = (
        ("events follow the task", events_follow_the_task, "deadline then work, local dates"),
        ("operations close the gap", operations_close_the_gap, "insert, match, patch, delete"),
    )
    for name, check, expected in checks:
        try:
            check()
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
