"""Phase 4b: with no notifier the loop queues posts and digests, claims nothing and sends nothing.

The digest slot is midnight UTC, so NOW (16:00 UTC) is past it, and a task 29 hours overdue is
past its last late reminder by the slot. `due_in(-1440)` is yesterday at 16:00, which is overdue
enough for a notice but not for that day's digest.
"""

from datetime import time
from itertools import count

import pytest

from docket import clock, core, ids, reminders
from docket.store import LoopStatus, Store
from tests.notifier_cases import NOW, FakeNotifier, due_in
from tests.support import store as store

MARK = "Phase 4b given test: remove this marker"
MIDNIGHT = time(0)
LATER = time(23, 59)
UTC_ZONE = "UTC"


@pytest.fixture(autouse=True)
def fixed(monkeypatch: pytest.MonkeyPatch) -> None:
    """One clock moment and counted retry keys, both read through their modules."""
    keys = count(1)
    monkeypatch.setattr(clock, "now", lambda: NOW)
    monkeypatch.setattr(ids, "new_id", lambda: f"k{next(keys)}")


def overdue(opened: Store, title: str, minutes: float) -> str:
    task = core.create_task(opened, title=title, source="owner", deadline=due_in(minutes))
    return task.id


@pytest.mark.xfail(reason=MARK, strict=True)
def test_a_pass_with_no_notifier_queues_one_post_and_claims_nothing(store: Store) -> None:
    task_id = overdue(store, "Synthetic overdue notice", -1440)
    assert reminders.send_due(store, None) == 1
    posts = store.posts(task_id)
    assert [(post.key, post.claimed_at, post.sent_at) for post in posts] == [("k1", None, None)]


@pytest.mark.xfail(reason=MARK, strict=True)
def test_a_second_pass_with_no_notifier_queues_nothing_more(store: Store) -> None:
    task_id = overdue(store, "Synthetic overdue once", -1440)
    first = reminders.send_due(store, None)
    second = reminders.send_due(store, None)
    assert (first, second) == (1, 0)
    assert [post.key for post in store.posts(task_id)] == ["k1"]


@pytest.mark.xfail(reason=MARK, strict=True)
def test_every_overdue_task_gets_its_own_post(store: Store) -> None:
    first = overdue(store, "Synthetic overdue one", -1440)
    second = overdue(store, "Synthetic overdue two", -1500)
    assert reminders.send_due(store, None) == 2
    assert [post.key for post in store.posts(first)] == ["k1"]
    assert [post.key for post in store.posts(second)] == ["k2"]


@pytest.mark.xfail(reason=MARK, strict=True)
def test_a_pass_with_a_notifier_still_sends(store: Store) -> None:
    task_id = overdue(store, "Synthetic delivered notice", -1440)
    notifier = FakeNotifier()
    assert reminders.send_due(store, notifier) == 1
    posts = store.posts(task_id)
    assert [(post.key, post.sent_at) for post in posts] == [("k1", NOW)]
    assert [sent.key for sent in notifier.delivered] == ["k1"]


@pytest.mark.xfail(reason=MARK, strict=True)
def test_the_digest_is_queued_and_never_sent(store: Store) -> None:
    task_id = overdue(store, "Synthetic digest task", -1740)
    assert reminders.send_digest(store, None, zone=UTC_ZONE, at=MIDNIGHT) is True
    found = store.digest(NOW.date())
    assert found is not None
    assert (found.key, found.task_ids, found.claimed_at, found.sent_at) == (
        "k1",
        (task_id,),
        None,
        None,
    )


@pytest.mark.xfail(reason=MARK, strict=True)
def test_the_digest_is_queued_once_a_day(store: Store) -> None:
    overdue(store, "Synthetic digest once", -1740)
    first = reminders.send_digest(store, None, zone=UTC_ZONE, at=MIDNIGHT)
    second = reminders.send_digest(store, None, zone=UTC_ZONE, at=MIDNIGHT)
    assert (first, second) == (True, False)
    found = store.digest(NOW.date())
    assert found is not None
    assert (found.key, found.sent_at) == ("k1", None)


@pytest.mark.xfail(reason=MARK, strict=True)
def test_an_emptied_digest_is_marked_sent_without_a_notifier(store: Store) -> None:
    task_id = overdue(store, "Synthetic emptied digest", -1740)
    assert reminders.send_digest(store, None, zone=UTC_ZONE, at=MIDNIGHT) is True
    core.change_state(store, task_id, "done", actor="owner")
    assert reminders.send_digest(store, None, zone=UTC_ZONE, at=MIDNIGHT) is False
    found = store.digest(NOW.date())
    assert found is not None
    assert (found.claimed_at, found.sent_at) == (None, NOW)


@pytest.mark.xfail(reason=MARK, strict=True)
def test_nothing_is_queued_before_the_slot(store: Store) -> None:
    overdue(store, "Synthetic early digest", -1740)
    assert reminders.send_digest(store, None, zone=UTC_ZONE, at=LATER) is False
    assert store.digest(NOW.date()) is None


@pytest.mark.xfail(reason=MARK, strict=True)
def test_a_pass_reports_what_it_queued(store: Store) -> None:
    overdue(store, "Synthetic whole pass", -1740)
    result = reminders.run_pass(store, None, zone=UTC_ZONE, at=MIDNIGHT)
    assert result == reminders.PassResult(sent=1, digest=True, failed=(), skipped=())


@pytest.mark.xfail(reason=MARK, strict=True)
def test_the_loop_runs_with_no_notifier_and_records_the_pass(store: Store) -> None:
    overdue(store, "Synthetic looped pass", -1740)

    class StopAfterOnePass:
        """A Stop that lets one pass run and then ends the loop, without waiting."""

        def is_set(self) -> bool:
            return False

        def wait(self, timeout: float) -> bool:
            return True

    passes = reminders.run_loop(store, None, zone=UTC_ZONE, at=MIDNIGHT, stop=StopAfterOnePass())
    assert passes == 1
    assert store.loop_status() == LoopStatus(
        pass_at=NOW,
        sent=1,
        digest=True,
        reminders_failures=0,
        digest_failures=0,
        skipped=(),
    )
