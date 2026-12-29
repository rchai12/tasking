"""Phase 7a: migration 9's two calendar tables and the store methods that work them.

`calendar_queue` holds one row per desired event, superseded in place and deleted once it is
written; `calendar_links` remembers what was last written, so the planner can see that there is
nothing to do. Nothing here speaks to Google: every value is synthetic.

The new names do not exist yet, so each test reaches them inside its body and carries the marker.
"""

import sqlite3
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

from docket.schema import MIGRATIONS, SCHEMA_VERSION
from docket.store import TRANSACTION_MESSAGE, UNKNOWN_TASK_MESSAGE, Store, StoreError
from tests.support import path as path
from tests.support import store as store

MARK = "Phase 7a given test: remove this marker"
T0 = datetime(2026, 12, 29, 15, 0, tzinfo=UTC)
LATER = T0 + timedelta(minutes=10)
ZONE = "America/New_York"
DAY = date(2026, 12, 31)
START = datetime(2026, 12, 31, 14, 0, tzinfo=UTC)
END = datetime(2026, 12, 31, 14, 30, tzinfo=UTC)
# 32 lowercase hex characters, as `ids.new_id()` makes and Google's base32hex alphabet allows.
EVENT = "0123456789abcdef0123456789abcdef"
OTHER = "fedcba9876543210fedcba9876543210"
CALENDAR = "synthetic-tasks@group.calendar.example"


def names() -> ModuleType:
    from docket import store as module

    return module


def add(opened: Store, title: str = "Pay rent") -> str:
    with opened.transaction():
        task = opened.insert_task(
            title=title,
            state="open",
            deadline=None,
            work=None,
            source="owner",
            provider=None,
            message_id=None,
            link=None,
            at=T0,
        )
    return task.id


def queue(opened: Store, task_id: str, **changes: Any) -> Any:
    """Queue one all-day deadline insert, with any field replaced by a keyword."""
    row: dict[str, Any] = {
        "kind": "deadline",
        "action": "insert",
        "event_id": EVENT,
        "title": "Pay rent",
        "zone": ZONE,
        "day": DAY,
        "start_at": None,
        "end_at": None,
        "at": T0,
    }
    row.update(changes)
    with opened.transaction():
        return opened.queue_calendar_write(task_id, **row)


def test_the_names() -> None:
    from docket import domain

    module = names()
    assert (SCHEMA_VERSION, len(MIGRATIONS)) == (9, 9)
    assert module.CALENDAR_KIND_MESSAGE == "invalid calendar kind"
    assert module.CALENDAR_ACTION_MESSAGE == "invalid calendar action"
    assert module.EVENT_ID_MESSAGE == "invalid event id"
    assert module.CALENDAR_WRITE_MESSAGE == "invalid calendar write"
    assert module.UNKNOWN_CALENDAR_WRITE_MESSAGE == "unknown calendar write"
    assert domain.CALENDAR_KINDS == ("deadline", "work")
    assert domain.CALENDAR_ACTIONS == ("insert", "patch", "delete")
    assert domain.DEADLINE_EVENT_MINUTES == 30


def test_the_two_calendar_tables_hold_their_columns(store: Store) -> None:
    queued = store._connection.execute("PRAGMA table_info(calendar_queue)").fetchall()
    linked = store._connection.execute("PRAGMA table_info(calendar_links)").fetchall()
    assert [column["name"] for column in queued] == [
        "number",
        "task",
        "kind",
        "action",
        "event_id",
        "title",
        "zone",
        "day",
        "start_at",
        "end_at",
        "attempts",
        "queued_at",
        "next_try_at",
        "claimed_at",
    ]
    assert [column["name"] for column in linked] == [
        "task",
        "kind",
        "event_id",
        "calendar_id",
        "title",
        "zone",
        "day",
        "start_at",
        "end_at",
        "written_at",
    ]


def test_a_queued_write_comes_back_numbered_and_due_at_once(store: Store) -> None:
    task_id = add(store)
    write = queue(store, task_id)
    assert (write.id, write.task_id) == ("c1", task_id)
    assert (write.kind, write.action) == ("deadline", "insert")
    assert (write.event_id, write.title, write.zone, write.day) == (EVENT, "Pay rent", ZONE, DAY)
    assert (write.start_at, write.end_at, write.attempts, write.claimed_at) == (None, None, 0, None)
    assert (write.queued_at, write.next_try_at) == (T0, T0)
    assert store.calendar_writes() == [write]


def test_queueing_again_supersedes_the_row_and_keeps_its_id_event_and_first_queued_at(
    store: Store,
) -> None:
    task_id = add(store)
    queue(store, task_id)
    again = queue(store, task_id, action="patch", event_id=OTHER, title="Pay the rent", at=LATER)
    assert (again.id, again.event_id, again.queued_at) == ("c1", EVENT, T0)
    assert (again.action, again.title, again.next_try_at) == ("patch", "Pay the rent", LATER)
    assert store.calendar_writes() == [again]


def test_superseding_clears_a_claim_and_the_attempts(store: Store) -> None:
    task_id = add(store)
    write = queue(store, task_id)
    with store.transaction():
        store.fail_calendar_write(write.id, claimed_at=None, next_try_at=LATER)
    again = queue(store, task_id, at=LATER)
    assert (again.attempts, again.claimed_at, again.next_try_at) == (0, None, LATER)


def test_a_deadline_and_a_work_event_are_two_rows_of_one_task(store: Store) -> None:
    task_id = add(store)
    queue(store, task_id)
    queue(store, task_id, kind="work", event_id=OTHER, day=None, start_at=START, end_at=END)
    assert [(row.id, row.kind) for row in store.calendar_writes(task_id)] == [
        ("c1", "deadline"),
        ("c2", "work"),
    ]


def test_claiming_takes_what_is_due_and_leaves_what_is_not(store: Store) -> None:
    first = add(store, "Pay rent")
    second = add(store, "Call the bank")
    queue(store, first)
    later = queue(store, second)
    with store.transaction():
        store.fail_calendar_write(later.id, claimed_at=None, next_try_at=T0 + timedelta(hours=1))
    with store.transaction():
        claimed = store.claim_calendar_writes(at=LATER, stale_before=T0)
    assert [row.id for row in claimed] == ["c1"]
    assert [row.claimed_at for row in claimed] == [LATER]


def test_a_claim_holds_until_it_goes_stale(store: Store) -> None:
    task_id = add(store)
    queue(store, task_id)
    fresh = T0 - timedelta(minutes=5)
    with store.transaction():
        store.claim_calendar_writes(at=T0, stale_before=fresh)
    with store.transaction():
        again = store.claim_calendar_writes(at=T0 + timedelta(minutes=2), stale_before=fresh)
    assert again == []
    with store.transaction():
        stale = store.claim_calendar_writes(at=LATER, stale_before=T0 + timedelta(minutes=5))
    assert [row.id for row in stale] == ["c1"]


def test_failing_a_write_counts_the_attempt_releases_it_and_moves_the_next_try(
    store: Store,
) -> None:
    task_id = add(store)
    queue(store, task_id)
    with store.transaction():
        (claimed,) = store.claim_calendar_writes(at=T0, stale_before=T0 - timedelta(minutes=5))
    with store.transaction():
        store.fail_calendar_write(claimed.id, claimed_at=T0, next_try_at=LATER)
    (row,) = store.calendar_writes()
    assert (row.attempts, row.claimed_at, row.next_try_at) == (1, None, LATER)


def test_settling_an_insert_removes_the_row_and_records_what_was_written(store: Store) -> None:
    task_id = add(store)
    write = queue(store, task_id)
    with store.transaction():
        store.settle_calendar_write(write.id, calendar_id=CALENDAR, at=LATER)
    assert store.calendar_writes() == []
    (link,) = store.calendar_links(task_id)
    assert (link.task_id, link.kind, link.event_id, link.calendar_id) == (
        task_id,
        "deadline",
        EVENT,
        CALENDAR,
    )
    assert (link.title, link.zone, link.day, link.start_at, link.end_at) == (
        "Pay rent",
        ZONE,
        DAY,
        None,
        None,
    )
    assert link.written_at == LATER


def test_settling_a_patch_rewrites_the_one_link(store: Store) -> None:
    task_id = add(store)
    first = queue(store, task_id)
    with store.transaction():
        store.settle_calendar_write(first.id, calendar_id=CALENDAR, at=T0)
    second = queue(store, task_id, action="patch", day=None, start_at=START, end_at=END, at=LATER)
    with store.transaction():
        store.settle_calendar_write(second.id, calendar_id=CALENDAR, at=LATER)
    (link,) = store.calendar_links(task_id)
    assert (link.event_id, link.day, link.start_at, link.end_at) == (EVENT, None, START, END)


def test_settling_a_delete_removes_the_row_and_the_link(store: Store) -> None:
    task_id = add(store)
    first = queue(store, task_id)
    with store.transaction():
        store.settle_calendar_write(first.id, calendar_id=CALENDAR, at=T0)
    gone = queue(
        store,
        task_id,
        action="delete",
        title=None,
        zone=None,
        day=None,
        start_at=None,
        end_at=None,
        at=LATER,
    )
    with store.transaction():
        store.settle_calendar_write(gone.id, calendar_id=CALENDAR, at=LATER)
    assert store.calendar_writes() == []
    assert store.calendar_links(task_id) == []


@pytest.mark.parametrize(
    "write",
    [
        lambda opened, task_id, row: opened.queue_calendar_write(task_id, **row),
        lambda opened, task_id, row: opened.claim_calendar_writes(at=T0, stale_before=T0),
        lambda opened, task_id, row: opened.fail_calendar_write(
            "c1", claimed_at=None, next_try_at=T0
        ),
        lambda opened, task_id, row: opened.settle_calendar_write(
            "c1", calendar_id=CALENDAR, at=T0
        ),
    ],
    ids=["queue", "claim", "fail", "settle"],
)
def test_every_calendar_write_needs_a_transaction(store: Store, write: Any) -> None:
    task_id = add(store)
    row = {
        "kind": "deadline",
        "action": "insert",
        "event_id": EVENT,
        "title": "Pay rent",
        "zone": ZONE,
        "day": DAY,
        "start_at": None,
        "end_at": None,
        "at": T0,
    }
    with pytest.raises(StoreError, match=TRANSACTION_MESSAGE):
        write(store, task_id, row)


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"kind": "party"}, "invalid calendar kind"),
        ({"kind": 7}, "invalid calendar kind"),
        ({"action": "upsert"}, "invalid calendar action"),
        ({"event_id": "ABCDEF0123456789"}, "invalid event id"),
        ({"event_id": "abcz"}, "invalid event id"),
        ({"event_id": 7}, "invalid event id"),
        ({"title": None}, "invalid calendar write"),
        ({"zone": None}, "invalid calendar write"),
        ({"day": None}, "invalid calendar write"),
        ({"start_at": START, "end_at": END}, "invalid calendar write"),
        ({"day": None, "start_at": START, "end_at": None}, "invalid calendar write"),
        (
            {"day": None, "start_at": START.replace(tzinfo=None), "end_at": END},
            "invalid calendar write",
        ),
        ({"action": "delete"}, "invalid calendar write"),
        ({"day": None, "start_at": END, "end_at": START}, "invalid calendar write"),
        ({"day": None, "start_at": START, "end_at": START}, "invalid calendar write"),
        ({"action": 7}, "invalid calendar action"),
    ],
    ids=[
        "kind",
        "kind-type",
        "action",
        "upper-event",
        "event-alphabet",
        "event-type",
        "no-title",
        "no-zone",
        "neither",
        "both",
        "no-end",
        "naive",
        "delete-with-fields",
        "backwards",
        "same-instant",
        "action-type",
    ],
)
def test_a_calendar_write_that_breaks_a_rule_is_refused(
    store: Store, changes: dict[str, Any], message: str
) -> None:
    task_id = add(store)
    with pytest.raises(StoreError, match=message):
        queue(store, task_id, **changes)
    assert store.calendar_writes() == []


def test_a_write_for_an_unknown_task_is_refused(store: Store) -> None:
    with pytest.raises(StoreError, match=UNKNOWN_TASK_MESSAGE):
        queue(store, "t9")


@pytest.mark.parametrize(
    "write_id", ["c9", "c0", "p1", "x", ""], ids=["gone", "zero", "post", "bad", "empty"]
)
def test_settling_or_failing_a_write_that_is_not_there_is_refused(
    store: Store, write_id: str
) -> None:
    module = names()
    with pytest.raises(StoreError, match=module.UNKNOWN_CALENDAR_WRITE_MESSAGE):
        with store.transaction():
            store.settle_calendar_write(write_id, calendar_id=CALENDAR, at=T0)
    with pytest.raises(StoreError, match=module.UNKNOWN_CALENDAR_WRITE_MESSAGE):
        with store.transaction():
            store.fail_calendar_write(write_id, claimed_at=None, next_try_at=T0)


def test_a_bad_stored_calendar_time_is_refused(store: Store, path: Path) -> None:
    task_id = add(store)
    queue(store, task_id)
    raw = sqlite3.connect(path, isolation_level=None)
    raw.execute("UPDATE calendar_queue SET queued_at = 'nonsense'")
    raw.close()
    with pytest.raises(StoreError, match="invalid stored calendar time"):
        store.calendar_writes()


# Corrections item 2 of the spec: added once the code existed, so these three carry no marker.


@pytest.mark.parametrize(
    "task_id", ["t9", "x", "c1", ""], ids=["gone", "bad", "wrong-letter", "empty"]
)
def test_reading_a_task_that_is_not_there_gives_nothing(store: Store, task_id: str) -> None:
    owner = add(store)
    written = queue(store, owner)
    with store.transaction():
        store.settle_calendar_write(written.id, calendar_id=CALENDAR, at=LATER)
    work = queue(store, owner, kind="work", event_id=OTHER, day=None, start_at=START, end_at=END)
    assert store.calendar_writes() == [work]
    assert [link.kind for link in store.calendar_links(owner)] == ["deadline"]
    assert store.calendar_writes(task_id) == []
    assert store.calendar_links(task_id) == []


def test_failing_with_a_claim_that_does_not_match_changes_nothing(store: Store) -> None:
    task_id = add(store)
    queue(store, task_id)
    with store.transaction():
        (claimed,) = store.claim_calendar_writes(at=T0, stale_before=T0 - timedelta(minutes=5))
    with store.transaction():
        store.fail_calendar_write(claimed.id, claimed_at=None, next_try_at=LATER)
    (row,) = store.calendar_writes()
    assert (row.attempts, row.claimed_at, row.next_try_at) == (0, T0, T0)


def test_the_two_tables_refuse_a_row_that_breaks_their_own_rules(store: Store, path: Path) -> None:
    add(store)
    raw = sqlite3.connect(path, isolation_level=None)
    row: dict[str, Any] = {
        "task": 1,
        "kind": "work",
        "action": "insert",
        "event_id": OTHER,
        "title": "Pay rent",
        "zone": ZONE,
        "day": DAY.isoformat(),
        "queued_at": T0.isoformat(),
        "next_try_at": T0.isoformat(),
    }

    def insert(**changes: Any) -> None:
        values = row | changes
        names = ", ".join(values)
        marks = ", ".join("?" for _ in values)
        statement = f"INSERT INTO calendar_queue ({names}) VALUES ({marks})"
        raw.execute(statement, tuple(values.values()))

    try:
        insert()
        with pytest.raises(sqlite3.IntegrityError):
            insert()
        with pytest.raises(sqlite3.IntegrityError):
            insert(kind="deadline", start_at=START.isoformat(), end_at=END.isoformat())
        with pytest.raises(sqlite3.IntegrityError):
            insert(kind="deadline", event_id="abcd")
        with pytest.raises(sqlite3.IntegrityError):
            insert(kind="deadline", day="2026-13-45")
        with pytest.raises(sqlite3.IntegrityError):
            raw.execute(
                "INSERT INTO calendar_links (task, kind, event_id, calendar_id, title, zone, "
                "day, start_at, end_at, written_at) "
                "VALUES (1, 'deadline', ?, ?, 'Pay rent', ?, NULL, NULL, NULL, ?)",
                (EVENT, CALENDAR, ZONE, T0.isoformat()),
            )
    finally:
        raw.close()
