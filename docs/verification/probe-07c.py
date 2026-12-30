"""Phase 7c from outside pytest: core queuing, still sending nothing.

The oracle checks the worked instants with the standard library alone: the local date of an
all-day event, the thirty-minute deadline span, and the daylight-saving date that is still
the previous evening in America/New_York.

The core checks then create, edit, cancel and reopen through `docket.core` and read
`calendar_queue`. An older task planted with `insert_task` queues nothing on done and
queues its events on a title edit. A restart keeps the waiting row. Nothing here speaks
to Google, claims a row, or settles one except where a check must plant a link.

On today's code `ids.new_event_id` is missing and create queues nothing, so each core
check prints FAIL and the run ends with a positive FAILURES count. The oracle still
prints ok.

Run from the repository root:
.venv/bin/python docs/verification/probe-07c.py
"""

import sys
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
ZONE = "America/New_York"
TITLE = "Synthetic calendar task"
DAY = date(2026, 11, 20)
DST_DAY = date(2026, 3, 7)
DEADLINE_AT = datetime(2026, 11, 20, 22, 0, tzinfo=UTC)
DEADLINE_END = datetime(2026, 11, 20, 22, 30, tzinfo=UTC)
LATE_SAME_DAY = datetime(2026, 11, 21, 2, 0, tzinfo=UTC)
DST_AT = datetime(2026, 3, 8, 4, 30, tzinfo=UTC)
NOW = datetime(2026, 12, 29, 15, 0, tzinfo=UTC)
LATER = datetime(2026, 12, 29, 15, 10, tzinfo=UTC)
EVENT = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"


def oracle() -> None:
    zone = ZoneInfo(ZONE)
    assert DEADLINE_AT.astimezone(zone).date() == DAY
    assert LATE_SAME_DAY.astimezone(zone).date() == DAY
    assert LATE_SAME_DAY.date() == date(2026, 11, 21)
    assert DST_AT.astimezone(zone).date() == DST_DAY
    assert DST_AT.date() == date(2026, 3, 8)
    assert DEADLINE_AT + timedelta(minutes=30) == DEADLINE_END


def _ready():
    sys.path.insert(0, str(ROOT / "src"))
    from docket import clock, core, ids
    from docket.deadlines import Deadline
    from docket.store import Store

    return clock, core, ids, Deadline, Store


def _open(store_cls, folder: str):
    return store_cls(Path(folder) / "docket.sqlite3")


def event_id_is_its_own_source() -> None:
    _clock, _core, ids, _deadline, _store = _ready()
    value = ids.new_event_id()
    if len(value) != 32 or value != value.lower():
        raise AssertionError(f"new_event_id returned {value!r}")
    from docket.domain import valid_event_id

    if not valid_event_id(value):
        raise AssertionError("new_event_id is not a valid event id")


def create_queues_an_all_day_insert() -> None:
    clock, core, ids, Deadline, Store = _ready()
    clock.now = lambda: NOW
    ids.new_event_id = lambda: EVENT
    with TemporaryDirectory() as folder:
        with _open(Store, folder) as store:
            core.create_task(
                store,
                title=TITLE,
                source="owner",
                deadline=Deadline(DEADLINE_AT, ZONE, False),
            )
            rows = store.calendar_writes()
            if len(rows) != 1:
                raise AssertionError(f"create queued {len(rows)} rows")
            row = rows[0]
            got = (row.kind, row.action, row.event_id, row.title, row.day)
            want = ("deadline", "insert", EVENT, TITLE, DAY)
            if got != want:
                raise AssertionError(f"create queued {got}, expected {want}")
        with _open(Store, folder) as again:
            held = again.calendar_writes()
            if len(held) != 1 or held[0].event_id != EVENT:
                raise AssertionError("restart lost the waiting insert")


def cancel_before_send_queues_a_delete() -> None:
    clock, core, ids, Deadline, Store = _ready()
    moments = iter([NOW, LATER])
    clock.now = lambda: next(moments)
    ids.new_event_id = lambda: EVENT
    with TemporaryDirectory() as folder:
        with _open(Store, folder) as store:
            core.create_task(
                store,
                title=TITLE,
                source="owner",
                deadline=Deadline(DEADLINE_AT, ZONE, False),
            )
            first = store.calendar_writes()[0]
            core.change_state(store, "t1", "cancel", actor="owner")
            row = store.calendar_writes()[0]
            got = (row.id, row.action, row.event_id, row.title)
            want = (first.id, "delete", EVENT, None)
            if got != want:
                raise AssertionError(f"cancel before send queued {got}, expected {want}")


def older_done_queues_nothing_and_edit_queues() -> None:
    clock, core, ids, Deadline, Store = _ready()
    clock.now = lambda: LATER
    ids.new_event_id = lambda: EVENT
    with TemporaryDirectory() as folder:
        with _open(Store, folder) as store:
            with store.transaction():
                store.insert_task(
                    title=TITLE,
                    state="open",
                    deadline=Deadline(DEADLINE_AT, ZONE, False),
                    work=None,
                    source="owner",
                    provider=None,
                    message_id=None,
                    link=None,
                    at=NOW,
                )
            core.change_state(store, "t1", "done", actor="owner")
            if store.calendar_writes() != []:
                raise AssertionError("done of an older task queued a write")
    with TemporaryDirectory() as folder:
        with _open(Store, folder) as store:
            with store.transaction():
                store.insert_task(
                    title=TITLE,
                    state="open",
                    deadline=Deadline(DEADLINE_AT, ZONE, False),
                    work=None,
                    source="owner",
                    provider=None,
                    message_id=None,
                    link=None,
                    at=NOW,
                )
            core.edit_task(store, "t1", actor="owner", title="Revised synthetic title")
            rows = store.calendar_writes()
            if len(rows) != 1 or rows[0].action != "insert":
                raise AssertionError(f"edit of an older task queued {rows}")
            if rows[0].title != "Revised synthetic title":
                raise AssertionError(f"older edit queued title {rows[0].title!r}")


def main() -> None:
    oracle()
    print("literal and DST oracle ok")
    if "--oracle-only" in sys.argv:
        print("FAILURES 0")
        return
    failures = 0
    checks = (
        (
            "event ids have their own source",
            event_id_is_its_own_source,
            "32 lowercase hex characters from new_event_id",
        ),
        (
            "create queues and survives restart",
            create_queues_an_all_day_insert,
            "one all-day insert, still there after reopen",
        ),
        (
            "cancel before send queues a delete",
            cancel_before_send_queues_a_delete,
            "same row, same event id, action delete",
        ),
        (
            "older done queues nothing and edit queues",
            older_done_queues_nothing_and_edit_queues,
            "done leaves the queue empty, a title edit inserts",
        ),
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
