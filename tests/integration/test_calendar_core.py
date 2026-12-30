"""Phase 7c: `docket.core` queues calendar operations with every approved change.

Create, a title edit, a deadline change, a work-time change, done, cancel and reopen each
leave `calendar_queue` holding what the calendar should next be told. Nothing here sends,
claims or settles except the test setup that plants a last-written link.

`ids.new_event_id` does not exist yet, so `stub_events` sets it with `raising=False`. This file
imports only names that exist today, and each test fails on the missing queuing and carries the
marker.
"""

from datetime import UTC, date, datetime

import pytest

from docket import core
from docket.deadlines import Deadline, WorkTime
from docket.store import Store
from tests.support import fixed_times
from tests.support import store as store

MARK = "Phase 7c given test: remove this marker"
NOW = "2026-12-29T15:00:00+00:00"
LATER = "2026-12-29T15:10:00+00:00"
AGAIN = "2026-12-29T15:20:00+00:00"
AT_NOW = datetime(2026, 12, 29, 15, 0, tzinfo=UTC)
AT_LATER = datetime(2026, 12, 29, 15, 10, tzinfo=UTC)
ZONE = "America/New_York"
TITLE = "Synthetic calendar task"
DONE_TITLE = "Done: Synthetic calendar task"
DAY = date(2026, 11, 20)
LATE_SAME_DAY = datetime(2026, 11, 21, 2, 0, tzinfo=UTC)
DST_AT = datetime(2026, 3, 8, 4, 30, tzinfo=UTC)
DST_DAY = date(2026, 3, 7)
DEADLINE_AT = datetime(2026, 11, 20, 22, 0, tzinfo=UTC)
WORK_AT = datetime(2026, 11, 20, 14, 0, tzinfo=UTC)
WORK_END = datetime(2026, 11, 20, 15, 30, tzinfo=UTC)
TIMED_AT = datetime(2026, 11, 20, 19, 0, tzinfo=UTC)
TIMED_END = datetime(2026, 11, 20, 19, 30, tzinfo=UTC)
DATE_ONLY = Deadline(DEADLINE_AT, ZONE, False)
TIMED = Deadline(TIMED_AT, ZONE, True)
LATE_DATE = Deadline(LATE_SAME_DAY, ZONE, False)
DST_DATE = Deadline(DST_AT, ZONE, False)
WORK = WorkTime(WORK_AT, 90, ZONE)
OTHER_WORK = WorkTime(datetime(2026, 11, 20, 16, 0, tzinfo=UTC), 60, ZONE)
OTHER_WORK_START = datetime(2026, 11, 20, 16, 0, tzinfo=UTC)
OTHER_WORK_END = datetime(2026, 11, 20, 17, 0, tzinfo=UTC)
OTHER_ZONE = "America/Chicago"
TIMED_OTHER_ZONE = Deadline(TIMED_AT, OTHER_ZONE, True)
OTHER_WORK_OTHER_ZONE = WorkTime(OTHER_WORK_START, 60, OTHER_ZONE)
EVENT_A = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
EVENT_B = "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"
CALENDAR = "synthetic-tasks@group.calendar.example"
DONE_REQUEST = {"tool": "complete_task", "id": "t1"}
GMAIL = {
    "provider": "gmail",
    "message_id": "synthetic/7c",
    "link": "https://mail.example/7c",
}


class QueueBroken(Exception):
    pass


def stub_events(monkeypatch: pytest.MonkeyPatch, *values: str) -> None:
    from docket import ids

    found = iter(values)
    monkeypatch.setattr(ids, "new_event_id", lambda: next(found), raising=False)


def settle_all(opened: Store, at: datetime) -> None:
    with opened.transaction():
        for row in opened.calendar_writes():
            opened.settle_calendar_write(row.id, calendar_id=CALENDAR, at=at)


def seed_older(opened: Store, *, state: str = "open") -> str:
    with opened.transaction():
        task = opened.insert_task(
            title=TITLE,
            state=state,
            deadline=DATE_ONLY,
            work=None,
            source="owner",
            provider=None,
            message_id=None,
            link=None,
            at=AT_NOW,
        )
    return task.id


def queued(opened: Store) -> list[tuple[object, ...]]:
    return [
        (
            row.kind,
            row.action,
            row.event_id,
            row.title,
            row.zone,
            row.day,
            row.start_at,
            row.end_at,
        )
        for row in opened.calendar_writes()
    ]


@pytest.mark.xfail(strict=True, reason=MARK)
def test_creating_a_task_with_a_date_only_deadline_queues_an_all_day_insert(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    stub_events(monkeypatch, EVENT_A, EVENT_B)
    fixed_times(monkeypatch, NOW, LATER)
    core.create_task(store, title=TITLE, source="owner", deadline=DATE_ONLY)
    assert queued(store) == [
        ("deadline", "insert", EVENT_A, TITLE, ZONE, DAY, None, None),
    ]
    core.create_task(store, title=TITLE, source="owner", deadline=LATE_DATE)
    assert queued(store)[1] == ("deadline", "insert", EVENT_B, TITLE, ZONE, DAY, None, None)


@pytest.mark.xfail(strict=True, reason=MARK)
def test_creating_a_task_with_a_timed_deadline_queues_a_thirty_minute_insert(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    stub_events(monkeypatch, EVENT_A)
    fixed_times(monkeypatch, NOW)
    core.create_task(store, title=TITLE, source="owner", deadline=TIMED)
    assert queued(store) == [
        ("deadline", "insert", EVENT_A, TITLE, ZONE, None, TIMED_AT, TIMED_END),
    ]


@pytest.mark.xfail(strict=True, reason=MARK)
def test_creating_a_task_with_a_work_time_queues_a_timed_work_insert(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    stub_events(monkeypatch, EVENT_A)
    fixed_times(monkeypatch, NOW)
    core.create_task(store, title=TITLE, source="owner", work=WORK)
    assert queued(store) == [
        ("work", "insert", EVENT_A, TITLE, ZONE, None, WORK_AT, WORK_END),
    ]


@pytest.mark.xfail(strict=True, reason=MARK)
def test_creating_a_task_with_both_queues_deadline_then_work(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    stub_events(monkeypatch, EVENT_A, EVENT_B)
    fixed_times(monkeypatch, NOW)
    core.create_task(store, title=TITLE, source="owner", deadline=DATE_ONLY, work=WORK)
    assert queued(store) == [
        ("deadline", "insert", EVENT_A, TITLE, ZONE, DAY, None, None),
        ("work", "insert", EVENT_B, TITLE, ZONE, None, WORK_AT, WORK_END),
    ]


@pytest.mark.xfail(strict=True, reason=MARK)
def test_creating_a_task_with_neither_queues_nothing(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    stub_events(monkeypatch, EVENT_A)
    fixed_times(monkeypatch, NOW, LATER)
    core.create_task(store, title=TITLE, source="owner")
    assert store.calendar_writes() == []
    assert store.calendar_links("t1") == []
    core.edit_task(store, "t1", actor="owner", deadline=DATE_ONLY)
    assert queued(store) == [
        ("deadline", "insert", EVENT_A, TITLE, ZONE, DAY, None, None),
    ]


@pytest.mark.xfail(strict=True, reason=MARK)
def test_a_title_edit_after_settle_queues_a_patch(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    stub_events(monkeypatch, EVENT_A)
    fixed_times(monkeypatch, NOW, LATER)
    core.create_task(store, title=TITLE, source="owner", deadline=DATE_ONLY)
    settle_all(store, AT_NOW)
    core.edit_task(store, "t1", actor="owner", title="Revised synthetic title")
    assert queued(store) == [
        ("deadline", "patch", EVENT_A, "Revised synthetic title", ZONE, DAY, None, None),
    ]


@pytest.mark.xfail(strict=True, reason=MARK)
def test_a_deadline_change_after_settle_queues_a_patch(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    stub_events(monkeypatch, EVENT_A)
    fixed_times(monkeypatch, NOW, LATER, AGAIN)
    core.create_task(store, title=TITLE, source="owner", deadline=DATE_ONLY)
    settle_all(store, AT_NOW)
    core.edit_task(store, "t1", actor="owner", deadline=TIMED)
    assert queued(store) == [
        ("deadline", "patch", EVENT_A, TITLE, ZONE, None, TIMED_AT, TIMED_END),
    ]
    settle_all(store, AT_LATER)
    core.edit_task(store, "t1", actor="owner", deadline=TIMED_OTHER_ZONE)
    assert queued(store) == [
        ("deadline", "patch", EVENT_A, TITLE, OTHER_ZONE, None, TIMED_AT, TIMED_END),
    ]


@pytest.mark.xfail(strict=True, reason=MARK)
def test_a_work_time_change_after_settle_queues_a_patch(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    stub_events(monkeypatch, EVENT_A)
    fixed_times(monkeypatch, NOW, LATER, AGAIN)
    core.create_task(store, title=TITLE, source="owner", work=WORK)
    settle_all(store, AT_NOW)
    core.edit_task(store, "t1", actor="owner", work=OTHER_WORK)
    assert queued(store) == [
        (
            "work",
            "patch",
            EVENT_A,
            TITLE,
            ZONE,
            None,
            OTHER_WORK_START,
            OTHER_WORK_END,
        ),
    ]
    settle_all(store, AT_LATER)
    core.edit_task(store, "t1", actor="owner", work=OTHER_WORK_OTHER_ZONE)
    assert queued(store) == [
        ("work", "patch", EVENT_A, TITLE, OTHER_ZONE, None, OTHER_WORK_START, OTHER_WORK_END),
    ]


@pytest.mark.xfail(strict=True, reason=MARK)
def test_done_after_settle_queues_a_patch_with_done_in_front(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    stub_events(monkeypatch, EVENT_A)
    fixed_times(monkeypatch, NOW, LATER, AGAIN)
    core.create_task(store, title=TITLE, source="owner", deadline=DATE_ONLY)
    settle_all(store, AT_NOW)
    core.change_state(store, "t1", "done", actor="owner")
    assert queued(store) == [
        ("deadline", "patch", EVENT_A, DONE_TITLE, ZONE, DAY, None, None),
    ]
    settle_all(store, AT_LATER)
    core.change_state(store, "t1", "reopen", actor="owner")
    assert queued(store) == [
        ("deadline", "patch", EVENT_A, TITLE, ZONE, DAY, None, None),
    ]


@pytest.mark.xfail(strict=True, reason=MARK)
def test_cancel_after_settle_queues_a_delete(store: Store, monkeypatch: pytest.MonkeyPatch) -> None:
    stub_events(monkeypatch, EVENT_A)
    fixed_times(monkeypatch, NOW, LATER, AGAIN)
    core.create_task(store, title=TITLE, source="owner", deadline=DATE_ONLY)
    settle_all(store, AT_NOW)
    core.change_state(store, "t1", "cancel", actor="owner")
    assert queued(store) == [
        ("deadline", "delete", EVENT_A, None, None, None, None, None),
    ]
    core.change_state(store, "t1", "reopen", actor="owner")
    assert queued(store) == [
        ("deadline", "patch", EVENT_A, TITLE, ZONE, DAY, None, None),
    ]


@pytest.mark.xfail(strict=True, reason=MARK)
def test_reopen_after_a_settled_cancel_queues_an_insert(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    stub_events(monkeypatch, EVENT_A, EVENT_B)
    fixed_times(monkeypatch, NOW, LATER, AGAIN)
    core.create_task(store, title=TITLE, source="owner", deadline=DATE_ONLY)
    settle_all(store, AT_NOW)
    core.change_state(store, "t1", "cancel", actor="owner")
    settle_all(store, AT_LATER)
    core.change_state(store, "t1", "reopen", actor="owner")
    assert queued(store) == [
        ("deadline", "insert", EVENT_B, TITLE, ZONE, DAY, None, None),
    ]
    assert store.calendar_links("t1") == []


@pytest.mark.xfail(strict=True, reason=MARK)
def test_an_unsent_insert_stays_an_insert_when_the_deadline_changes(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    stub_events(monkeypatch, EVENT_A)
    fixed_times(monkeypatch, NOW, LATER)
    core.create_task(store, title=TITLE, source="owner", deadline=DATE_ONLY)
    first = store.calendar_writes()[0]
    core.edit_task(store, "t1", actor="owner", deadline=TIMED)
    row = store.calendar_writes()[0]
    assert (row.id, row.action, row.event_id, row.start_at, row.end_at, row.day) == (
        first.id,
        "insert",
        EVENT_A,
        TIMED_AT,
        TIMED_END,
        None,
    )
    assert row.queued_at == first.queued_at
    assert row.claimed_at is None


@pytest.mark.xfail(strict=True, reason=MARK)
def test_cancelling_before_send_queues_a_delete_with_the_same_event_id(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    stub_events(monkeypatch, EVENT_A)
    fixed_times(monkeypatch, NOW, LATER)
    core.create_task(store, title=TITLE, source="owner", deadline=DATE_ONLY)
    first = store.calendar_writes()[0]
    core.change_state(store, "t1", "cancel", actor="owner")
    row = store.calendar_writes()[0]
    assert (row.id, row.action, row.event_id, row.title) == (
        first.id,
        "delete",
        EVENT_A,
        None,
    )


@pytest.mark.xfail(strict=True, reason=MARK)
def test_done_before_send_keeps_the_insert_and_prefixes_the_title(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    stub_events(monkeypatch, EVENT_A)
    fixed_times(monkeypatch, NOW, LATER)
    core.create_task(store, title=TITLE, source="owner", deadline=DATE_ONLY)
    first = store.calendar_writes()[0]
    core.change_state(store, "t1", "done", actor="owner")
    row = store.calendar_writes()[0]
    assert (row.id, row.action, row.event_id, row.title) == (
        first.id,
        "insert",
        EVENT_A,
        DONE_TITLE,
    )


@pytest.mark.xfail(strict=True, reason=MARK)
def test_an_edit_back_to_the_link_replaces_the_waiting_patch(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    stub_events(monkeypatch, EVENT_A)
    fixed_times(monkeypatch, NOW, LATER, AGAIN)
    core.create_task(store, title=TITLE, source="owner", deadline=DATE_ONLY)
    settle_all(store, AT_NOW)
    core.edit_task(store, "t1", actor="owner", title="Revised synthetic title")
    waiting = store.calendar_writes()[0]
    core.edit_task(store, "t1", actor="owner", title=TITLE)
    row = store.calendar_writes()[0]
    assert (row.id, row.action, row.event_id, row.title, row.claimed_at) == (
        waiting.id,
        "patch",
        EVENT_A,
        TITLE,
        None,
    )


@pytest.mark.xfail(strict=True, reason=MARK)
def test_editing_an_older_task_queues_its_events(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    stub_events(monkeypatch, EVENT_A)
    seed_older(store)
    assert store.calendar_writes() == []
    fixed_times(monkeypatch, LATER)
    core.edit_task(store, "t1", actor="owner", title="Revised synthetic title")
    assert queued(store) == [
        ("deadline", "insert", EVENT_A, "Revised synthetic title", ZONE, DAY, None, None),
    ]


@pytest.mark.xfail(strict=True, reason=MARK)
@pytest.mark.parametrize("action", ["start", "done", "cancel"])
def test_start_done_and_cancel_of_an_older_task_queue_nothing(
    store: Store, monkeypatch: pytest.MonkeyPatch, action: str
) -> None:
    stub_events(monkeypatch, EVENT_A)
    seed_older(store)
    fixed_times(monkeypatch, LATER, AGAIN)
    core.change_state(store, "t1", action, actor="owner")
    assert store.calendar_writes() == []
    assert store.calendar_links("t1") == []
    if action == "start":
        core.edit_task(store, "t1", actor="owner", title="Revised synthetic title")
        assert queued(store) == [
            ("deadline", "insert", EVENT_A, "Revised synthetic title", ZONE, DAY, None, None),
        ]
        return
    core.change_state(store, "t1", "reopen", actor="owner")
    assert queued(store) == [
        ("deadline", "insert", EVENT_A, TITLE, ZONE, DAY, None, None),
    ]


@pytest.mark.xfail(strict=True, reason=MARK)
def test_reopening_an_older_done_task_queues_its_events(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    stub_events(monkeypatch, EVENT_A)
    seed_older(store, state="done")
    fixed_times(monkeypatch, LATER)
    core.change_state(store, "t1", "reopen", actor="owner")
    assert queued(store) == [
        ("deadline", "insert", EVENT_A, TITLE, ZONE, DAY, None, None),
    ]


@pytest.mark.xfail(strict=True, reason=MARK)
def test_start_of_a_queued_task_queues_nothing_more(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    stub_events(monkeypatch, EVENT_A)
    fixed_times(monkeypatch, NOW, LATER)
    core.create_task(store, title=TITLE, source="owner", deadline=DATE_ONLY)
    assert queued(store) == [
        ("deadline", "insert", EVENT_A, TITLE, ZONE, DAY, None, None),
    ]
    before = queued(store)
    core.change_state(store, "t1", "start", actor="owner")
    assert queued(store) == before


@pytest.mark.xfail(strict=True, reason=MARK)
@pytest.mark.parametrize("kind", ["snooze", "link"])
def test_snooze_and_an_email_link_queue_nothing(
    store: Store, monkeypatch: pytest.MonkeyPatch, kind: str
) -> None:
    stub_events(monkeypatch, EVENT_A)
    if kind == "snooze":
        fixed_times(monkeypatch, NOW, LATER)
        core.create_task(store, title=TITLE, source="owner", deadline=DATE_ONLY)
        assert queued(store) == [
            ("deadline", "insert", EVENT_A, TITLE, ZONE, DAY, None, None),
        ]
        before = queued(store)
        core.snooze_reminders_once(
            store,
            "t1",
            wait=30,
            client="agent",
            key="synthetic-snooze",
            request={"tool": "snooze_task", "id": "t1", "minutes": 30},
        )
        assert queued(store) == before
        return
    fixed_times(monkeypatch, NOW, LATER)
    core.create_task(store, title=TITLE, source="email", deadline=DATE_ONLY, **GMAIL)
    assert queued(store) == [
        ("deadline", "insert", EVENT_A, TITLE, ZONE, DAY, None, None),
    ]
    before = queued(store)
    core.add_link(
        store,
        "t1",
        client="email",
        key="synthetic-link",
        request={"tool": "links"},
        provider="gmail",
        message_id="synthetic/7c-follow",
        link="https://mail.example/7c-follow",
    )
    assert queued(store) == before


@pytest.mark.xfail(strict=True, reason=MARK)
def test_a_repeat_change_queues_nothing_more(store: Store, monkeypatch: pytest.MonkeyPatch) -> None:
    stub_events(monkeypatch, EVENT_A)
    fixed_times(monkeypatch, NOW, LATER, AGAIN)
    core.create_task(store, title=TITLE, source="owner", deadline=DATE_ONLY)
    assert queued(store) == [
        ("deadline", "insert", EVENT_A, TITLE, ZONE, DAY, None, None),
    ]
    before = queued(store)
    again = core.edit_task(store, "t1", actor="owner", title=TITLE)
    assert again.changed is False
    assert queued(store) == before
    core.change_state(store, "t1", "done", actor="owner")
    done_rows = queued(store)
    repeat = core.change_state(store, "t1", "done", actor="owner")
    assert repeat.changed is False
    assert queued(store) == done_rows


@pytest.mark.xfail(strict=True, reason=MARK)
def test_a_failed_queue_rolls_the_task_change_back(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    stub_events(monkeypatch, EVENT_A)
    fixed_times(monkeypatch, NOW)

    def broken(*args: object, **kwargs: object) -> None:
        raise QueueBroken

    monkeypatch.setattr(Store, "queue_calendar_write", broken)
    with pytest.raises(QueueBroken):
        core.create_task(store, title=TITLE, source="owner", deadline=DATE_ONLY)
    assert store.tasks() == []
    assert store.calendar_writes() == []


@pytest.mark.xfail(strict=True, reason=MARK)
def test_queuing_adds_no_audit_row(store: Store, monkeypatch: pytest.MonkeyPatch) -> None:
    stub_events(monkeypatch, EVENT_A)
    fixed_times(monkeypatch, NOW)
    core.create_task(store, title=TITLE, source="owner", deadline=DATE_ONLY)
    assert len(store.audit("t1")) == 1
    assert store.audit("t1")[0].action == "create"
    assert len(store.calendar_writes()) == 1


@pytest.mark.xfail(strict=True, reason=MARK)
def test_the_all_day_date_follows_the_deadlines_zone_across_dst(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    stub_events(monkeypatch, EVENT_A)
    fixed_times(monkeypatch, NOW)
    core.create_task(store, title=TITLE, source="owner", deadline=DST_DATE)
    assert queued(store) == [
        ("deadline", "insert", EVENT_A, TITLE, ZONE, DST_DAY, None, None),
    ]


@pytest.mark.xfail(strict=True, reason=MARK)
def test_clearing_a_deadline_after_settle_queues_a_delete(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    stub_events(monkeypatch, EVENT_A)
    fixed_times(monkeypatch, NOW, LATER)
    core.create_task(store, title=TITLE, source="owner", deadline=DATE_ONLY)
    settle_all(store, AT_NOW)
    core.edit_task(store, "t1", actor="owner", deadline=None)
    assert queued(store) == [
        ("deadline", "delete", EVENT_A, None, None, None, None, None),
    ]


@pytest.mark.xfail(strict=True, reason=MARK)
def test_keyed_create_and_edit_queue_the_same_way(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    stub_events(monkeypatch, EVENT_A)
    fixed_times(monkeypatch, NOW, LATER, AGAIN)
    first = core.create_task_once(
        store,
        client="agent",
        key="synthetic-create",
        request={"tool": "create_task", "title": TITLE},
        title=TITLE,
        source="agent",
        deadline=DATE_ONLY,
    )
    assert first.changed is True
    assert queued(store) == [
        ("deadline", "insert", EVENT_A, TITLE, ZONE, DAY, None, None),
    ]
    again = core.create_task_once(
        store,
        client="agent",
        key="synthetic-create",
        request={"tool": "create_task", "title": TITLE},
        title=TITLE,
        source="agent",
        deadline=DATE_ONLY,
    )
    assert again.changed is False
    assert queued(store) == [
        ("deadline", "insert", EVENT_A, TITLE, ZONE, DAY, None, None),
    ]
    settle_all(store, AT_LATER)
    edited = core.edit_task_once(
        store,
        "t1",
        client="agent",
        key="synthetic-deadline",
        request={"tool": "change_deadline"},
        deadline=TIMED,
    )
    assert edited.changed is True
    assert queued(store) == [
        ("deadline", "patch", EVENT_A, TITLE, ZONE, None, TIMED_AT, TIMED_END),
    ]


@pytest.mark.xfail(strict=True, reason=MARK)
def test_in_progress_keeps_the_same_events_as_open(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    stub_events(monkeypatch, EVENT_A)
    fixed_times(monkeypatch, NOW, LATER, AGAIN)
    core.create_task(store, title=TITLE, source="owner", deadline=DATE_ONLY)
    settle_all(store, AT_NOW)
    core.change_state(store, "t1", "start", actor="owner")
    assert store.calendar_writes() == []
    core.edit_task(store, "t1", actor="owner", title="Revised synthetic title")
    assert queued(store) == [
        ("deadline", "patch", EVENT_A, "Revised synthetic title", ZONE, DAY, None, None),
    ]


@pytest.mark.xfail(strict=True, reason=MARK)
def test_keyed_done_after_settle_queues_a_patch(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    stub_events(monkeypatch, EVENT_A)
    fixed_times(monkeypatch, NOW, LATER, AGAIN)
    core.create_task(store, title=TITLE, source="owner", deadline=DATE_ONLY)
    settle_all(store, AT_NOW)
    first = core.change_state_once(
        store,
        "t1",
        "done",
        client="agent",
        key="synthetic-done",
        request=DONE_REQUEST,
    )
    assert first.changed is True
    assert queued(store) == [
        ("deadline", "patch", EVENT_A, DONE_TITLE, ZONE, DAY, None, None),
    ]
    again = core.change_state_once(
        store,
        "t1",
        "done",
        client="agent",
        key="synthetic-done",
        request=DONE_REQUEST,
    )
    assert again.changed is False
    assert queued(store) == [
        ("deadline", "patch", EVENT_A, DONE_TITLE, ZONE, DAY, None, None),
    ]


@pytest.mark.xfail(strict=True, reason=MARK)
def test_reopen_while_a_delete_is_still_waiting_keeps_the_event_id(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    stub_events(monkeypatch, EVENT_A)
    fixed_times(monkeypatch, NOW, LATER, AGAIN)
    core.create_task(store, title=TITLE, source="owner", deadline=DATE_ONLY)
    core.change_state(store, "t1", "cancel", actor="owner")
    waiting = store.calendar_writes()[0]
    assert (waiting.action, waiting.event_id) == ("delete", EVENT_A)
    core.change_state(store, "t1", "reopen", actor="owner")
    row = store.calendar_writes()[0]
    assert queued(store) == [
        ("deadline", "insert", EVENT_A, TITLE, ZONE, DAY, None, None),
    ]
    assert (row.id, row.event_id, row.claimed_at) == (waiting.id, EVENT_A, None)
    assert store.calendar_links("t1") == []
