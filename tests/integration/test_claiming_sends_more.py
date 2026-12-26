"""Phase 4c: the digest branches of `acknowledge` and `report_failed`.

No given test acknowledges or fails a digest send (they all use a post), so the branch that marks
a digest sent and the branch that releases a digest claim need their own coverage.
"""

from datetime import datetime, timedelta

import pytest

from docket import clock, core, reads, sends
from docket.store import Store
from tests.notifier_cases import NOW, due_in
from tests.support import store as store

ZONE = "UTC"
SECRET = "k-synthetic-digest-4c"


@pytest.fixture(autouse=True)
def fixed(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(clock, "now", lambda: NOW)


def ago(minutes: float) -> datetime:
    return NOW - timedelta(minutes=minutes)


def make_task(opened: Store, title: str) -> str:
    task = core.create_task(opened, title=title, source="owner", deadline=due_in(-13 * 60))
    return task.id


def queue_digest(opened: Store, task_id: str, *, key: str, at_time: datetime) -> None:
    with opened.transaction():
        opened.queue_digest(NOW.date(), (task_id,), key=key, at=at_time)


def test_acknowledge_marks_a_claimed_digest_sent(store: Store) -> None:
    task_id = make_task(store, "Synthetic digest acknowledgement")
    queue_digest(store, task_id, key=SECRET, at_time=ago(40))
    sends.claim_sends(store, zone=ZONE)
    state = sends.acknowledge(store, "d1", SECRET)
    assert (state.kind, state.id, state.changed, state.sent_at) == (reads.DIGEST, "d1", True, NOW)
    assert store.digest_by_id("d1").sent_at == NOW


def test_report_failed_releases_a_claimed_digest(store: Store) -> None:
    task_id = make_task(store, "Synthetic digest failure")
    queue_digest(store, task_id, key=SECRET, at_time=ago(40))
    sends.claim_sends(store, zone=ZONE)
    state = sends.report_failed(store, "d1", SECRET)
    assert (state.kind, state.id, state.changed) == (reads.DIGEST, "d1", True)
    assert (state.claimed_at, state.sent_at) == (None, None)
    stored = store.digest_by_id("d1")
    assert (stored.claimed_at, stored.sent_at, stored.key) == (None, None, SECRET)
