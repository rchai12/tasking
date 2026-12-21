"""Phase 5h: the store counts the notices and digests still waiting to go out."""

from datetime import datetime, timedelta

import pytest

from docket import core
from docket.store import QueuedSends, Store, StoreError
from tests.notifier_cases import NOW, at, due_in
from tests.support import fixed_times
from tests.support import store as store

MARK = "Phase 5h given test: remove this marker"


def ago(minutes: float) -> datetime:
    return NOW - timedelta(minutes=minutes)


def make_task(opened: Store, monkeypatch: pytest.MonkeyPatch, title: str) -> str:
    """One open task two days from its deadline, so its reminders are all pending."""
    fixed_times(monkeypatch, at(0))
    task = core.create_task(opened, title=title, source="owner", deadline=due_in(2 * 24 * 60))
    return task.id


def queue_post(opened: Store, task_id: str, *, key: str, at_time: datetime) -> str:
    pending = [
        reminder
        for reminder in opened.reminders(task_id)
        if reminder.claimed_at is None and reminder.sent_at is None and reminder.voided_at is None
    ]
    reminder = pending[0]
    with opened.transaction():
        post = opened.queue_post(
            task_id, (reminder.id,), key=key, kind=reminder.kind, missed=0, at=at_time
        )
    return post.id


def queue_digest(opened: Store, task_id: str, *, key: str, at_time: datetime) -> str:
    with opened.transaction():
        digest = opened.queue_digest(NOW.date(), (task_id,), key=key, at=at_time)
    return digest.id


def reminder_number(opened: Store, task_id: str) -> int:
    return int(opened.reminders(task_id)[0].id[1:])


@pytest.mark.xfail(strict=True, reason=MARK)
def test_an_empty_store_has_nothing_queued(store: Store) -> None:
    assert store.queued_sends() == QueuedSends(posts=0, digests=0, oldest_queued_at=None)


@pytest.mark.xfail(strict=True, reason=MARK)
def test_an_unsent_post_is_counted(store: Store, monkeypatch: pytest.MonkeyPatch) -> None:
    task_id = make_task(store, monkeypatch, "Synthetic queued notice")
    queue_post(store, task_id, key="k1", at_time=ago(30))
    assert store.queued_sends() == QueuedSends(posts=1, digests=0, oldest_queued_at=ago(30))


@pytest.mark.xfail(strict=True, reason=MARK)
def test_a_sent_post_is_not_counted(store: Store, monkeypatch: pytest.MonkeyPatch) -> None:
    task_id = make_task(store, monkeypatch, "Synthetic sent notice")
    post_id = queue_post(store, task_id, key="k1", at_time=ago(30))
    with store.transaction():
        store.mark_post_sent(post_id, at=ago(29))
    assert store.queued_sends() == QueuedSends(posts=0, digests=0, oldest_queued_at=None)


@pytest.mark.xfail(strict=True, reason=MARK)
def test_a_post_whose_reminders_are_all_voided_is_not_counted(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    task_id = make_task(store, monkeypatch, "Synthetic voided notice")
    queue_post(store, task_id, key="k1", at_time=ago(30))
    with store.transaction():
        store.void_reminders(task_id, at=ago(20))
    assert store.queued_sends() == QueuedSends(posts=0, digests=0, oldest_queued_at=None)


@pytest.mark.xfail(strict=True, reason=MARK)
def test_an_unsent_digest_is_counted(store: Store, monkeypatch: pytest.MonkeyPatch) -> None:
    task_id = make_task(store, monkeypatch, "Synthetic queued digest")
    queue_digest(store, task_id, key="k1", at_time=ago(45))
    assert store.queued_sends() == QueuedSends(posts=0, digests=1, oldest_queued_at=ago(45))


@pytest.mark.xfail(strict=True, reason=MARK)
def test_a_sent_digest_is_not_counted(store: Store, monkeypatch: pytest.MonkeyPatch) -> None:
    task_id = make_task(store, monkeypatch, "Synthetic sent digest")
    digest_id = queue_digest(store, task_id, key="k1", at_time=ago(45))
    with store.transaction():
        store.mark_digest_sent(digest_id, at=ago(44))
    assert store.queued_sends() == QueuedSends(posts=0, digests=0, oldest_queued_at=None)


@pytest.mark.xfail(strict=True, reason=MARK)
def test_the_oldest_waiting_send_is_the_one_reported(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    task_id = make_task(store, monkeypatch, "Synthetic mixed queue")
    queue_post(store, task_id, key="k1", at_time=ago(10))
    queue_digest(store, task_id, key="k2", at_time=ago(40))
    assert store.queued_sends() == QueuedSends(posts=1, digests=1, oldest_queued_at=ago(40))


@pytest.mark.xfail(strict=True, reason=MARK)
def test_a_bad_stored_post_time_is_refused(store: Store, monkeypatch: pytest.MonkeyPatch) -> None:
    task_id = make_task(store, monkeypatch, "Synthetic bad post time")
    cursor = store._connection.execute(
        "INSERT INTO posts (task, key, kind, missed, queued_at) VALUES (?, ?, ?, ?, ?)",
        (int(task_id[1:]), "k9", "due", 0, "2026-11-20T16:00:00"),
    )
    post_number = int(cursor.lastrowid)
    store._connection.execute(
        "INSERT INTO post_reminders (post, reminder) VALUES (?, ?)",
        (post_number, reminder_number(store, task_id)),
    )
    with pytest.raises(StoreError) as raised:
        store.queued_sends()
    assert str(raised.value) == f"invalid stored post time: p{post_number}"


@pytest.mark.xfail(strict=True, reason=MARK)
def test_a_bad_stored_digest_time_is_refused(store: Store) -> None:
    cursor = store._connection.execute(
        "INSERT INTO digests (day, key, queued_at) VALUES (?, ?, ?)",
        ("2026-11-20", "k9", "2026-11-20T16:00:00"),
    )
    digest_number = int(cursor.lastrowid)
    with pytest.raises(StoreError) as raised:
        store.queued_sends()
    assert str(raised.value) == f"invalid stored digest time: d{digest_number}"
