"""Phase 4c: the store finds one send by its id, and a claim expires after five minutes.

`Store.post` and `Store.digest_by_id` answer `None` for anything that is not a stored send, so
`docket.sends` can refuse an unknown id without catching a `StoreError`. The expiry itself is
the store's, unchanged since Phase 3c; these tests pin it where `domain.CLAIM_MINUTES` now lives.
"""

from datetime import datetime, timedelta

import pytest

from docket import clock, core, domain
from docket.store import DailyDigest, Post, Store
from tests.notifier_cases import NOW, due_in
from tests.support import store as store

MARK = "Phase 4c given test: remove this marker"


@pytest.fixture(autouse=True)
def fixed(monkeypatch: pytest.MonkeyPatch) -> None:
    """The clock stands still at NOW, read through the module as the store's callers do."""
    monkeypatch.setattr(clock, "now", lambda: NOW)


def ago(minutes: float) -> datetime:
    return NOW - timedelta(minutes=minutes)


def window() -> timedelta:
    return timedelta(minutes=domain.CLAIM_MINUTES)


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
    with opened.transaction():
        return opened.queue_post(
            task_id, (pending[0].id,), key=key, kind="due", missed=0, at=at_time
        )


def queue_digest(opened: Store, task_id: str, *, key: str, at_time: datetime) -> DailyDigest:
    with opened.transaction():
        return opened.queue_digest(NOW.date(), (task_id,), key=key, at=at_time)


@pytest.mark.xfail(reason=MARK, strict=True)
def test_a_queued_post_is_found_by_its_id(store: Store) -> None:
    task_id = make_task(store, "Synthetic found notice")
    queued = queue_post(store, task_id, key="k1", at_time=ago(30))
    assert store.post("p1") == queued


@pytest.mark.xfail(reason=MARK, strict=True)
def test_a_queued_digest_is_found_by_its_id(store: Store) -> None:
    task_id = make_task(store, "Synthetic found digest")
    queued = queue_digest(store, task_id, key="k1", at_time=ago(30))
    assert store.digest_by_id("d1") == queued


@pytest.mark.xfail(reason=MARK, strict=True)
def test_an_id_that_names_no_send_is_not_found(store: Store) -> None:
    task_id = make_task(store, "Synthetic lookup")
    queue_post(store, task_id, key="k1", at_time=ago(30))
    queue_digest(store, task_id, key="k2", at_time=ago(30))
    for given in ("p2", "d1", "t1", "p", "p0", "px", ""):
        assert store.post(given) is None, given
    for given in ("d2", "p1", "t1", "d", "d0", "dx", ""):
        assert store.digest_by_id(given) is None, given


@pytest.mark.xfail(reason=MARK, strict=True)
def test_the_claim_window_is_five_minutes_and_lives_in_the_domain() -> None:
    assert domain.CLAIM_MINUTES == 5


@pytest.mark.xfail(reason=MARK, strict=True)
def test_a_claim_inside_the_window_is_not_claimed_again(store: Store) -> None:
    task_id = make_task(store, "Synthetic held notice")
    queue_post(store, task_id, key="k1", at_time=ago(30))
    with store.transaction():
        first = store.claim_posts(at=ago(4), stale_before=ago(4) - window())
    with store.transaction():
        again = store.claim_posts(at=NOW, stale_before=NOW - window())
    assert [(post.id, post.claimed_at) for post in first] == [("p1", ago(4))]
    assert again == []


@pytest.mark.xfail(reason=MARK, strict=True)
def test_a_claim_older_than_the_window_is_claimed_again_with_the_same_key(store: Store) -> None:
    task_id = make_task(store, "Synthetic expired notice")
    queue_post(store, task_id, key="k1", at_time=ago(30))
    with store.transaction():
        store.claim_posts(at=ago(6), stale_before=ago(6) - window())
    with store.transaction():
        again = store.claim_posts(at=NOW, stale_before=NOW - window())
    assert [(post.id, post.key, post.claimed_at) for post in again] == [("p1", "k1", NOW)]


@pytest.mark.xfail(reason=MARK, strict=True)
def test_a_released_claim_is_claimed_again_at_once(store: Store) -> None:
    task_id = make_task(store, "Synthetic released notice")
    queue_post(store, task_id, key="k1", at_time=ago(30))
    with store.transaction():
        claimed = store.claim_posts(at=ago(1), stale_before=ago(1) - window())
        store.release_post(claimed[0].id, claimed_at=claimed[0].claimed_at)
    with store.transaction():
        again = store.claim_posts(at=NOW, stale_before=NOW - window())
    assert [(post.id, post.key) for post in again] == [("p1", "k1")]
    assert store.post("p1").sent_at is None


@pytest.mark.xfail(reason=MARK, strict=True)
def test_a_sent_post_is_never_claimed_again(store: Store) -> None:
    task_id = make_task(store, "Synthetic sent notice")
    queued = queue_post(store, task_id, key="k1", at_time=ago(30))
    with store.transaction():
        store.mark_post_sent(queued.id, at=ago(10))
    with store.transaction():
        again = store.claim_posts(at=NOW, stale_before=NOW - window())
    assert (again, store.post("p1").sent_at) == ([], ago(10))
