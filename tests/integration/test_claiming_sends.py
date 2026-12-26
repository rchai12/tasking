"""Phase 4c: `docket.sends`, the claim, the acknowledgement and the release Hermes drives.

One `claim_sends` claims everything claimable in one transaction and hands back each send with
the retry key the loop persisted at queue time. `acknowledge` and `report_failed` identify a send
by that id and that key alone: the claim is never inspected, so a late acknowledgement is still
honoured, and nothing here writes an audit row or a request key.
"""

from datetime import datetime, timedelta

import pytest

from docket import clock, core, domain, reads, sends
from docket.store import DailyDigest, Post, Store
from tests.notifier_cases import NOW, due_in
from tests.support import store as store

MARK = "Phase 4c given test: remove this marker"
ZONE = "UTC"
SECRET = "k-synthetic-retry-4c"
DIGEST_TITLE = "Synthetic claimed digest"
DUE_TEXT = "This is now due."
HEADING = "Still open past their deadlines: 1 task."


@pytest.fixture(autouse=True)
def fixed(monkeypatch: pytest.MonkeyPatch) -> None:
    """The clock stands still at NOW, which `sends` reads once per call through the module."""
    monkeypatch.setattr(clock, "now", lambda: NOW)


class Ticker:
    """A clock that counts the reads, for the one-read-per-call test."""

    def __init__(self) -> None:
        self.reads = 0

    def now(self) -> datetime:
        self.reads += 1
        return NOW


def ago(minutes: float) -> datetime:
    return NOW - timedelta(minutes=minutes)


def window() -> timedelta:
    return timedelta(minutes=domain.CLAIM_MINUTES)


def make_task(opened: Store, title: str) -> str:
    """One open task 13 hours past its deadline, so it is past its last late reminder."""
    task = core.create_task(opened, title=title, source="owner", deadline=due_in(-13 * 60))
    return task.id


def make_fresh_task(opened: Store, title: str) -> str:
    """One open task only an hour past its deadline, short of its last late reminder."""
    task = core.create_task(opened, title=title, source="owner", deadline=due_in(-60))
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


def claim_at(opened: Store, moment: datetime) -> None:
    """Claim every claimable post as of `moment`, the way an earlier run would have."""
    with opened.transaction():
        opened.claim_posts(at=moment, stale_before=moment - window())


def refused(code: str, call) -> None:
    with pytest.raises(sends.SendRefused) as raised:
        call()
    assert raised.value.code == code


@pytest.mark.xfail(reason=MARK, strict=True)
def test_an_empty_queue_claims_nothing(store: Store) -> None:
    assert sends.claim_sends(store, zone=ZONE) == ()


@pytest.mark.xfail(reason=MARK, strict=True)
def test_a_queued_post_is_claimed_with_its_key_and_its_text(store: Store) -> None:
    task_id = make_task(store, "Synthetic claimed notice")
    queue_post(store, task_id, key=SECRET, at_time=ago(30))
    claimed = sends.claim_sends(store, zone=ZONE)
    assert [found.key for found in claimed] == [SECRET]
    send = claimed[0].send
    assert (send.kind, send.id, send.task_id, send.text) == (reads.POST, "p1", task_id, DUE_TEXT)
    assert (send.queued_at, send.claimed_at) == (ago(30), NOW)
    assert send.title == "Synthetic claimed notice"
    assert store.post("p1").claimed_at == NOW


@pytest.mark.xfail(reason=MARK, strict=True)
def test_a_queued_digest_is_claimed_with_its_key_and_its_lines(store: Store) -> None:
    task_id = make_task(store, DIGEST_TITLE)
    queue_digest(store, task_id, key=SECRET, at_time=ago(40))
    claimed = sends.claim_sends(store, zone=ZONE)
    assert [found.key for found in claimed] == [SECRET]
    send = claimed[0].send
    assert (send.kind, send.id, send.day) == (reads.DIGEST, "d1", NOW.date())
    assert (send.task_id, send.title, send.text) == (None, None, None)
    assert send.heading == HEADING
    assert [(line.task_id, line.title) for line in send.lines] == [(task_id, DIGEST_TITLE)]
    assert send.lines[0].text.startswith("Was due ")
    assert store.digest_by_id("d1").claimed_at == NOW


@pytest.mark.xfail(reason=MARK, strict=True)
def test_a_second_claim_inside_the_window_claims_nothing(store: Store) -> None:
    task_id = make_task(store, "Synthetic held notice")
    queue_post(store, task_id, key=SECRET, at_time=ago(30))
    queue_digest(store, task_id, key="k2", at_time=ago(40))
    first = sends.claim_sends(store, zone=ZONE)
    assert [found.send.id for found in first] == ["d1", "p1"]
    assert sends.claim_sends(store, zone=ZONE) == ()


@pytest.mark.xfail(reason=MARK, strict=True)
def test_a_claim_after_the_window_carries_the_same_key(store: Store) -> None:
    task_id = make_task(store, "Synthetic expired notice")
    queue_post(store, task_id, key=SECRET, at_time=ago(30))
    claim_at(store, ago(6))
    claimed = sends.claim_sends(store, zone=ZONE)
    assert [(found.send.id, found.key) for found in claimed] == [("p1", SECRET)]


@pytest.mark.xfail(reason=MARK, strict=True)
def test_a_claim_another_run_still_holds_is_left_alone(store: Store) -> None:
    task_id = make_task(store, "Synthetic busy notice")
    queue_post(store, task_id, key=SECRET, at_time=ago(30))
    claim_at(store, ago(4))
    assert sends.claim_sends(store, zone=ZONE) == ()
    assert store.post("p1").claimed_at == ago(4)


@pytest.mark.xfail(reason=MARK, strict=True)
def test_a_digest_whose_tasks_all_ended_is_never_claimed(store: Store) -> None:
    task_id = make_task(store, "Synthetic emptied digest")
    queue_digest(store, task_id, key=SECRET, at_time=ago(40))
    core.change_state(store, task_id, "done", actor="owner")
    assert sends.claim_sends(store, zone=ZONE) == ()
    assert store.digest_by_id("d1").claimed_at is None


@pytest.mark.xfail(reason=MARK, strict=True)
def test_a_digest_whose_task_is_not_long_enough_overdue_is_not_claimed(store: Store) -> None:
    task_id = make_fresh_task(store, "Synthetic fresh digest")
    queue_digest(store, task_id, key=SECRET, at_time=ago(40))
    assert sends.claim_sends(store, zone=ZONE) == ()
    assert store.digest_by_id("d1").claimed_at is None


@pytest.mark.xfail(reason=MARK, strict=True)
def test_claimed_sends_come_back_in_the_order_list_sends_shows(store: Store) -> None:
    task_id = make_task(store, "Synthetic mixed queue")
    queue_post(store, task_id, key=SECRET, at_time=ago(10))
    queue_digest(store, task_id, key="k2", at_time=ago(40))
    listed = [send.id for send in reads.queued_sends(store, zone=ZONE)]
    claimed = [found.send.id for found in sends.claim_sends(store, zone=ZONE)]
    assert (listed, claimed) == (["d1", "p1"], ["d1", "p1"])


@pytest.mark.xfail(reason=MARK, strict=True)
def test_acknowledge_marks_the_post_and_its_reminders_sent(store: Store) -> None:
    task_id = make_task(store, "Synthetic acknowledged notice")
    queue_post(store, task_id, key=SECRET, at_time=ago(30))
    sends.claim_sends(store, zone=ZONE)
    state = sends.acknowledge(store, "p1", SECRET)
    assert (state.kind, state.id, state.changed) == (reads.POST, "p1", True)
    assert (state.queued_at, state.claimed_at, state.sent_at) == (ago(30), NOW, NOW)
    assert store.post("p1").sent_at == NOW
    assert [reminder.sent_at for reminder in store.reminders(task_id) if reminder.sent_at] == [NOW]


@pytest.mark.xfail(reason=MARK, strict=True)
def test_acknowledging_a_sent_send_again_changes_nothing(store: Store) -> None:
    task_id = make_task(store, "Synthetic twice acknowledged")
    queue_post(store, task_id, key=SECRET, at_time=ago(30))
    sends.claim_sends(store, zone=ZONE)
    sends.acknowledge(store, "p1", SECRET)
    again = sends.acknowledge(store, "p1", SECRET)
    assert (again.changed, again.sent_at) == (False, NOW)
    assert store.queued_posts() == []


@pytest.mark.xfail(reason=MARK, strict=True)
def test_acknowledge_honours_the_key_after_the_claim_expired(store: Store) -> None:
    task_id = make_task(store, "Synthetic late acknowledgement")
    queue_post(store, task_id, key=SECRET, at_time=ago(30))
    claim_at(store, ago(6))
    sends.claim_sends(store, zone=ZONE)
    state = sends.acknowledge(store, "p1", SECRET)
    assert (state.changed, state.sent_at, state.claimed_at) == (True, NOW, NOW)


@pytest.mark.xfail(reason=MARK, strict=True)
def test_acknowledge_accepts_a_send_that_was_never_claimed(store: Store) -> None:
    task_id = make_task(store, "Synthetic unclaimed acknowledgement")
    queue_post(store, task_id, key=SECRET, at_time=ago(30))
    state = sends.acknowledge(store, "p1", SECRET)
    assert (state.changed, state.claimed_at, state.sent_at) == (True, None, NOW)


@pytest.mark.xfail(reason=MARK, strict=True)
def test_acknowledge_refuses_a_wrong_key_and_changes_nothing(store: Store) -> None:
    task_id = make_task(store, "Synthetic wrong key")
    queue_post(store, task_id, key=SECRET, at_time=ago(30))
    sends.claim_sends(store, zone=ZONE)
    refused(sends.WRONG_KEY, lambda: sends.acknowledge(store, "p1", "k-not-the-key"))
    refused(sends.WRONG_KEY, lambda: sends.acknowledge(store, "p1", SECRET.upper()))
    assert store.post("p1").sent_at is None


@pytest.mark.xfail(reason=MARK, strict=True)
def test_acknowledge_refuses_an_id_that_names_no_send(store: Store) -> None:
    task_id = make_task(store, "Synthetic unknown send")
    queue_post(store, task_id, key=SECRET, at_time=ago(30))
    for given in ("p2", "d1", "t1", "p", "p0", "px", ""):
        refused(sends.UNKNOWN_SEND, lambda name=given: sends.acknowledge(store, name, SECRET))


@pytest.mark.xfail(reason=MARK, strict=True)
def test_report_failed_releases_the_claim_and_nothing_else(store: Store) -> None:
    task_id = make_task(store, "Synthetic released notice")
    queue_post(store, task_id, key=SECRET, at_time=ago(30))
    sends.claim_sends(store, zone=ZONE)
    state = sends.report_failed(store, "p1", SECRET)
    assert (state.kind, state.id, state.changed) == (reads.POST, "p1", True)
    assert (state.claimed_at, state.sent_at) == (None, None)
    stored = store.post("p1")
    assert (stored.claimed_at, stored.sent_at, stored.key) == (None, None, SECRET)
    assert [found.key for found in sends.claim_sends(store, zone=ZONE)] == [SECRET]


@pytest.mark.xfail(reason=MARK, strict=True)
def test_report_failed_on_a_send_no_one_claimed_changes_nothing(store: Store) -> None:
    task_id = make_task(store, "Synthetic unclaimed failure")
    queue_post(store, task_id, key=SECRET, at_time=ago(30))
    state = sends.report_failed(store, "p1", SECRET)
    assert (state.changed, state.claimed_at, state.sent_at) == (False, None, None)


@pytest.mark.xfail(reason=MARK, strict=True)
def test_report_failed_on_a_sent_send_changes_nothing(store: Store) -> None:
    task_id = make_task(store, "Synthetic failure after sending")
    queue_post(store, task_id, key=SECRET, at_time=ago(30))
    sends.claim_sends(store, zone=ZONE)
    sends.acknowledge(store, "p1", SECRET)
    state = sends.report_failed(store, "p1", SECRET)
    assert (state.changed, state.claimed_at, state.sent_at) == (False, NOW, NOW)
    assert store.post("p1").sent_at == NOW


@pytest.mark.xfail(reason=MARK, strict=True)
def test_report_failed_refuses_a_wrong_key_and_keeps_the_claim(store: Store) -> None:
    task_id = make_task(store, "Synthetic failure wrong key")
    queue_post(store, task_id, key=SECRET, at_time=ago(30))
    sends.claim_sends(store, zone=ZONE)
    refused(sends.WRONG_KEY, lambda: sends.report_failed(store, "p1", "k-not-the-key"))
    refused(sends.UNKNOWN_SEND, lambda: sends.report_failed(store, "d1", SECRET))
    assert store.post("p1").claimed_at == NOW


@pytest.mark.xfail(reason=MARK, strict=True)
def test_the_three_functions_read_the_clock_once(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    task_id = make_task(store, "Synthetic one read")
    queue_post(store, task_id, key=SECRET, at_time=ago(30))
    ticker = Ticker()
    monkeypatch.setattr(clock, "now", ticker.now)
    for call in (
        lambda: sends.claim_sends(store, zone=ZONE),
        lambda: sends.report_failed(store, "p1", SECRET),
        lambda: sends.acknowledge(store, "p1", SECRET),
    ):
        ticker.reads = 0
        call()
        assert ticker.reads == 1
