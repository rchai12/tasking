"""Phase 4b: the store lists the notices and digests still waiting, not only their counts."""

from datetime import date, datetime, timedelta

import pytest

from docket import clock, core
from docket.store import DailyDigest, Post, QueuedSends, Store
from tests.notifier_cases import NOW, due_in
from tests.support import store as store

MARK = "Phase 4b given test: remove this marker"


@pytest.fixture(autouse=True)
def fixed(monkeypatch: pytest.MonkeyPatch) -> None:
    """The clock stands still at NOW, read through the module as the store's callers do."""
    monkeypatch.setattr(clock, "now", lambda: NOW)


def ago(minutes: float) -> datetime:
    return NOW - timedelta(minutes=minutes)


def make_task(opened: Store, title: str) -> str:
    """One open task two days from its deadline, so its reminders are all pending."""
    task = core.create_task(opened, title=title, source="owner", deadline=due_in(2 * 24 * 60))
    return task.id


def queue_post(opened: Store, task_id: str, *, key: str, at_time: datetime) -> Post:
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
    return post


def queue_digest(
    opened: Store, task_id: str, *, day: date, key: str, at_time: datetime
) -> DailyDigest:
    with opened.transaction():
        digest = opened.queue_digest(day, (task_id,), key=key, at=at_time)
    return digest


@pytest.mark.xfail(reason=MARK, strict=True)
def test_an_empty_store_lists_no_queued_sends(store: Store) -> None:
    assert (store.queued_posts(), store.queued_digests()) == ([], [])


@pytest.mark.xfail(reason=MARK, strict=True)
def test_a_queued_post_is_listed_whole(store: Store) -> None:
    task_id = make_task(store, "Synthetic queued notice")
    queued = queue_post(store, task_id, key="k1", at_time=ago(30))
    assert (queued.claimed_at, queued.sent_at) == (None, None)
    assert store.queued_posts() == [queued]


@pytest.mark.xfail(reason=MARK, strict=True)
def test_a_claimed_post_stays_and_a_sent_post_goes(store: Store) -> None:
    first = make_task(store, "Synthetic claimed notice")
    second = make_task(store, "Synthetic sent notice")
    queue_post(store, first, key="k1", at_time=ago(30))
    sent = queue_post(store, second, key="k2", at_time=ago(20))
    with store.transaction():
        store.claim_posts(at=ago(10), stale_before=ago(15), task_id=first)
        store.mark_post_sent(sent.id, at=ago(5))
    assert [(post.key, post.claimed_at) for post in store.queued_posts()] == [("k1", ago(10))]


@pytest.mark.xfail(reason=MARK, strict=True)
def test_a_post_whose_reminders_are_all_voided_is_not_listed(store: Store) -> None:
    task_id = make_task(store, "Synthetic voided notice")
    queue_post(store, task_id, key="k1", at_time=ago(30))
    with store.transaction():
        store.void_reminders(task_id, at=ago(20))
    assert store.queued_posts() == []


@pytest.mark.xfail(reason=MARK, strict=True)
def test_the_lists_come_back_oldest_first(store: Store) -> None:
    first = make_task(store, "Synthetic newer notice")
    second = make_task(store, "Synthetic older notice")
    queue_post(store, first, key="k1", at_time=ago(10))
    queue_post(store, second, key="k2", at_time=ago(40))
    queue_digest(store, first, day=NOW.date(), key="k3", at_time=ago(20))
    queue_digest(store, second, day=NOW.date() - timedelta(days=1), key="k4", at_time=ago(50))
    assert [post.key for post in store.queued_posts()] == ["k2", "k1"]
    assert [digest.key for digest in store.queued_digests()] == ["k4", "k3"]


@pytest.mark.xfail(reason=MARK, strict=True)
def test_the_lists_agree_with_the_counts(store: Store) -> None:
    task_id = make_task(store, "Synthetic mixed queue")
    queue_post(store, task_id, key="k1", at_time=ago(10))
    queue_digest(store, task_id, day=NOW.date(), key="k2", at_time=ago(40))
    counts = store.queued_sends()
    assert counts == QueuedSends(posts=1, digests=1, oldest_queued_at=ago(40))
    listed = (len(store.queued_posts()), len(store.queued_digests()))
    assert listed == (counts.posts, counts.digests)
