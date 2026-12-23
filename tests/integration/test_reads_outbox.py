"""Phase 4b: what Hermes reads of the queue and of the service's health.

`reads.queued_sends` renders each waiting send with the text `views` already owns, and
`reads.status_record` gathers the stored loop row, the counts and the problems in one answer.
Neither carries a retry key: claiming is Phase 4c's.
"""

from datetime import date, datetime, timedelta

import pytest

from docket import clock, core, reads
from docket.problems import Problem
from docket.store import DailyDigest, LoopStatus, Post, QueuedSends, Store
from tests.notifier_cases import NOW, due_in
from tests.support import store as store

MARK = "Phase 4b given test: remove this marker"
ZONE = "UTC"
DUE_TEXT = "This is now due."
MISSED_TEXT = "Missed while docket was offline: 2 reminders.\nThis is now due."


@pytest.fixture(autouse=True)
def fixed(monkeypatch: pytest.MonkeyPatch) -> None:
    """The clock stands still at NOW, which `reads` reads once through the module."""
    monkeypatch.setattr(clock, "now", lambda: NOW)


def ago(minutes: float) -> datetime:
    return NOW - timedelta(minutes=minutes)


def make_task(opened: Store, title: str) -> str:
    """One open task two days from its deadline, so its reminders are all pending."""
    task = core.create_task(opened, title=title, source="owner", deadline=due_in(2 * 24 * 60))
    return task.id


def queue_post(opened: Store, task_id: str, *, key: str, missed: int, at_time: datetime) -> Post:
    """One queued notice of kind `due`, over as many pending reminders as `missed` needs."""
    pending = [
        reminder
        for reminder in opened.reminders(task_id)
        if reminder.claimed_at is None and reminder.sent_at is None and reminder.voided_at is None
    ]
    chosen = tuple(reminder.id for reminder in pending[: max(missed, 1)])
    assert len(chosen) == max(missed, 1)
    with opened.transaction():
        post = opened.queue_post(task_id, chosen, key=key, kind="due", missed=missed, at=at_time)
    return post


def queue_digest(
    opened: Store, task_ids: tuple[str, ...], *, day: date, key: str, at_time: datetime
) -> DailyDigest:
    with opened.transaction():
        digest = opened.queue_digest(day, task_ids, key=key, at=at_time)
    return digest


def test_an_empty_queue_reads_as_no_sends(store: Store) -> None:
    assert reads.queued_sends(store, zone=ZONE) == ()


def test_a_queued_post_carries_its_title_and_notice_text(store: Store) -> None:
    task_id = make_task(store, "Synthetic queued notice")
    queue_post(store, task_id, key="k1", missed=0, at_time=ago(30))
    assert reads.queued_sends(store, zone=ZONE) == (
        reads.QueuedSend(
            kind=reads.POST,
            id="p1",
            queued_at=ago(30),
            claimed_at=None,
            task_id=task_id,
            title="Synthetic queued notice",
            text=DUE_TEXT,
        ),
    )


def test_a_coalesced_post_carries_the_missed_line(store: Store) -> None:
    task_id = make_task(store, "Synthetic coalesced notice")
    queue_post(store, task_id, key="k1", missed=2, at_time=ago(30))
    found = reads.queued_sends(store, zone=ZONE)
    assert [(send.id, send.text) for send in found] == [("p1", MISSED_TEXT)]


def test_a_queued_digest_carries_its_day_heading_and_lines(store: Store) -> None:
    task_id = make_task(store, "Synthetic digest task")
    queue_digest(store, (task_id,), day=NOW.date(), key="k1", at_time=ago(40))
    found = reads.queued_sends(store, zone=ZONE)
    assert len(found) == 1
    send = found[0]
    assert (send.kind, send.id, send.day, send.claimed_at) == (
        reads.DIGEST,
        "d1",
        NOW.date(),
        None,
    )
    assert send.heading == "Still open past their deadlines: 1 task."
    assert (send.task_id, send.title, send.text) == (None, None, None)
    lines = [(line.task_id, line.title) for line in send.lines]
    assert lines == [(task_id, "Synthetic digest task")]
    assert send.lines[0].text.startswith("Was due ")


def test_a_digest_leaves_out_a_task_that_ended(store: Store) -> None:
    first = make_task(store, "Synthetic still open")
    second = make_task(store, "Synthetic finished")
    queue_digest(store, (first, second), day=NOW.date(), key="k1", at_time=ago(40))
    core.change_state(store, second, "done", actor="owner")
    send = reads.queued_sends(store, zone=ZONE)[0]
    assert [line.task_id for line in send.lines] == [first]
    assert send.heading == "Still open past their deadlines: 1 task."


def test_sends_come_back_oldest_first(store: Store) -> None:
    task_id = make_task(store, "Synthetic mixed queue")
    queue_post(store, task_id, key="k1", missed=0, at_time=ago(10))
    queue_digest(store, (task_id,), day=NOW.date(), key="k2", at_time=ago(40))
    found = reads.queued_sends(store, zone=ZONE)
    assert [(send.kind, send.id) for send in found] == [(reads.DIGEST, "d1"), (reads.POST, "p1")]


def test_sends_sort_by_time_then_kind_then_number(store: Store) -> None:
    """The newer post has the lower number, so a number-first sort would answer wrongly."""
    first = make_task(store, "Synthetic newer notice")
    second = make_task(store, "Synthetic older notice")
    queue_post(store, first, key="k1", missed=0, at_time=ago(10))
    queue_post(store, second, key="k2", missed=0, at_time=ago(50))
    queue_digest(store, (first,), day=NOW.date(), key="k3", at_time=ago(30))
    queue_digest(store, (second,), day=NOW.date() - timedelta(days=1), key="k4", at_time=ago(10))
    found = reads.queued_sends(store, zone=ZONE)
    assert [(send.kind, send.id, send.queued_at) for send in found] == [
        (reads.POST, "p2", ago(50)),
        (reads.DIGEST, "d1", ago(30)),
        (reads.DIGEST, "d2", ago(10)),
        (reads.POST, "p1", ago(10)),
    ]


def test_the_status_record_before_any_pass_has_no_loop_row(store: Store) -> None:
    assert reads.status_record(store) == reads.StatusRecord(
        loop=None,
        queue=QueuedSends(posts=0, digests=0, oldest_queued_at=None),
        problems=(),
    )


def test_the_status_record_holds_the_row_the_counts_and_the_problems(store: Store) -> None:
    task_id = make_task(store, "Synthetic waiting notice")
    queue_post(store, task_id, key="k1", missed=0, at_time=ago(30))
    stored = LoopStatus(
        pass_at=NOW,
        sent=1,
        digest=False,
        reminders_failures=0,
        digest_failures=0,
        skipped=(),
    )
    with store.transaction():
        store.save_loop_status(stored)
    assert reads.status_record(store) == reads.StatusRecord(
        loop=stored,
        queue=QueuedSends(posts=1, digests=0, oldest_queued_at=ago(30)),
        problems=(Problem("sends_queued", count=1, ids=(), at=ago(30)),),
    )
