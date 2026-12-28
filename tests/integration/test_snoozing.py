"""Phase 4d: the snooze, the keyed change Hermes makes when the owner asks for quiet.

A snooze voids every pending reminder of one task that would fire before the instant it names
and plans exactly one in its place, keeping the kind of the last one it replaced. It moves no
deadline, no work time and no state, writes no audit row, and is keyed like every other write:
the same request_key with the same arguments answers the first answer again.
"""

from datetime import datetime, timedelta

import pytest

from docket import clock, core, domain, sends, writes
from docket.store import Store
from tests.notifier_cases import NOW, due_in
from tests.support import store as store

MARK = "Phase 4d given test: remove this marker"
ZONE = "UTC"
HOME = "America/New_York"
KEY = "run-4d:step-1"
SECRET = "k-synthetic-retry-4d"
TITLE = "Synthetic snoozed task"


@pytest.fixture(autouse=True)
def fixed(monkeypatch: pytest.MonkeyPatch) -> None:
    """The clock stands still at NOW, which the snooze reads once through the module."""
    monkeypatch.setattr(clock, "now", lambda: NOW)


class Ticker:
    """A clock that counts the reads, for the one-read-per-call test."""

    def __init__(self) -> None:
        self.reads = 0

    def now(self) -> datetime:
        self.reads += 1
        return NOW


def after(minutes: float) -> datetime:
    return NOW + timedelta(minutes=minutes)


def instant(text: str, zone: str = ZONE) -> dict:
    """An `until` value in the deadline's shape; a date with no time means no time at all."""
    day, _, at_time = text.partition(" ")
    return {"date": day, "time": at_time or None, "time_zone": zone}


def make_task(opened: Store, *, minutes: float) -> str:
    """One open task whose deadline is `minutes` from NOW, with its reminders planned."""
    task = core.create_task(opened, title=TITLE, source="owner", deadline=due_in(minutes))
    return task.id


def pending(opened: Store, task_id: str) -> list[tuple[str, datetime]]:
    """Every reminder still waiting to fire, as (kind, fire_at), earliest first."""
    rows = [
        (reminder.kind, reminder.fire_at)
        for reminder in opened.reminders(task_id)
        if reminder.sent_at is None and reminder.voided_at is None
    ]
    return sorted(rows, key=lambda row: row[1])


def snooze(
    opened: Store,
    task_id: object,
    *,
    minutes: object = None,
    until: object = None,
    key: str = KEY,
) -> core.Outcome:
    return writes.snooze_task(opened, task_id, minutes=minutes, until=until, request_key=key)


def refused(code: str, call) -> None:
    """Every refusal of this path is a `WriteRefused` carrying the bare code."""
    with pytest.raises(writes.WriteRefused) as raised:
        call()
    assert raised.value.code == code


def test_the_bounds_are_five_minutes_and_a_day_and_live_in_the_domain() -> None:
    assert (domain.SNOOZE_MINUTES_MIN, domain.SNOOZE_MINUTES_MAX) == (5, 1440)


def test_a_snooze_voids_the_reminders_due_before_it_and_plans_one(store: Store) -> None:
    task_id = make_task(store, minutes=120)
    assert snooze(store, task_id, minutes=90).changed is True
    assert pending(store, task_id) == [
        ("before", after(90)),
        ("due", after(120)),
        ("late", after(150)),
        ("late", after(180)),
        ("late", after(240)),
        ("late", after(300)),
        ("late", after(360)),
        ("late", after(600)),
        ("late", after(840)),
    ]


def test_the_replacement_keeps_the_kind_of_the_last_reminder_it_replaced(store: Store) -> None:
    task_id = make_task(store, minutes=120)
    assert snooze(store, task_id, minutes=200).changed is True
    assert pending(store, task_id) == [
        ("late", after(200)),
        ("late", after(240)),
        ("late", after(300)),
        ("late", after(360)),
        ("late", after(600)),
        ("late", after(840)),
    ]


def test_the_reminders_after_the_snooze_are_left_exactly_as_they_were(store: Store) -> None:
    task_id = make_task(store, minutes=120)
    kept = [row for row in store.reminders(task_id) if row.fire_at > after(200)]
    snooze(store, task_id, minutes=200)
    assert [row for row in store.reminders(task_id) if row.fire_at > after(200)] == kept


def test_a_voided_reminder_keeps_its_kind_and_its_time(store: Store) -> None:
    task_id = make_task(store, minutes=120)
    snooze(store, task_id, minutes=90)
    voided = [row for row in store.reminders(task_id) if row.voided_at is not None]
    assert [(row.kind, row.fire_at, row.voided_at) for row in voided] == [
        ("before", after(60), NOW),
    ]


def test_a_reminder_exactly_at_the_instant_is_left_to_fire(store: Store) -> None:
    task_id = make_task(store, minutes=-30)
    snooze(store, task_id, minutes=90)
    voided = [row for row in store.reminders(task_id) if row.voided_at is not None]
    assert [(row.kind, row.fire_at) for row in voided] == [
        ("due", after(-30)),
        ("late", after(0)),
        ("late", after(30)),
    ]


def test_exactly_one_reminder_is_due_at_the_instant_the_snooze_names(store: Store) -> None:
    task_id = make_task(store, minutes=-30)
    snooze(store, task_id, minutes=120)
    due = store.due_reminders(after(120), task_id=task_id)
    assert [(row.kind, row.fire_at) for row in due] == [("late", after(120))]


def test_the_shortest_delay_the_domain_allows_is_accepted(store: Store) -> None:
    task_id = make_task(store, minutes=-30)
    assert snooze(store, task_id, minutes=domain.SNOOZE_MINUTES_MIN).changed is True
    assert pending(store, task_id)[0] == ("late", after(5))


def test_a_whole_day_is_accepted_and_quiets_every_reminder(store: Store) -> None:
    task_id = make_task(store, minutes=-30)
    assert snooze(store, task_id, minutes=domain.SNOOZE_MINUTES_MAX).changed is True
    assert pending(store, task_id) == [("late", after(1440))]


@pytest.mark.parametrize("minutes", [4, 1441], ids=["a-minute-short", "a-minute-too-far"])
def test_a_delay_outside_the_bounds_is_refused(store: Store, minutes: int) -> None:
    task_id = make_task(store, minutes=-30)
    refused("invalid_snooze", lambda: snooze(store, task_id, minutes=minutes))
    assert pending(store, task_id)[0] == ("due", after(-30))


def test_an_instant_in_the_deadline_shape_is_accepted(store: Store) -> None:
    task_id = make_task(store, minutes=120)
    assert snooze(store, task_id, until=instant("2026-11-20 17:30")).changed is True
    assert pending(store, task_id)[0] == ("before", after(90))


def test_an_instant_with_no_time_is_five_in_the_afternoon(store: Store) -> None:
    task_id = make_task(store, minutes=-30)
    assert snooze(store, task_id, until=instant("2026-11-20")).changed is True
    assert pending(store, task_id) == [
        ("late", after(60)),
        ("late", after(90)),
        ("late", after(150)),
        ("late", after(210)),
        ("late", after(450)),
        ("late", after(690)),
    ]


def test_an_instant_is_read_in_the_zone_it_names(store: Store) -> None:
    task_id = make_task(store, minutes=-30)
    assert snooze(store, task_id, until=instant("2026-11-20 12:00", HOME)).changed is True
    assert pending(store, task_id)[0] == ("late", after(60))


@pytest.mark.parametrize(
    "text",
    ["2026-11-20 15:00", "2026-11-22 16:00"],
    ids=["already-past", "two-days-away"],
)
def test_an_instant_outside_the_bounds_is_refused(store: Store, text: str) -> None:
    task_id = make_task(store, minutes=-30)
    refused("invalid_snooze", lambda: snooze(store, task_id, until=instant(text)))
    assert pending(store, task_id)[0] == ("due", after(-30))


@pytest.mark.parametrize(
    ("minutes", "until"),
    [(60, instant("2026-11-20 18:00")), (None, None)],
    ids=["both", "neither"],
)
def test_exactly_one_of_minutes_and_an_instant_is_required(
    store: Store,
    minutes: object,
    until: object,
) -> None:
    task_id = make_task(store, minutes=-30)
    refused("invalid_snooze", lambda: snooze(store, task_id, minutes=minutes, until=until))
    assert pending(store, task_id)[0] == ("due", after(-30))


@pytest.mark.parametrize("minutes", ["60", True, 60.0], ids=["text", "a-flag", "a-fraction"])
def test_minutes_that_are_not_a_whole_number_are_refused(store: Store, minutes: object) -> None:
    task_id = make_task(store, minutes=-30)
    refused("invalid_snooze", lambda: snooze(store, task_id, minutes=minutes))
    assert pending(store, task_id)[0] == ("due", after(-30))


@pytest.mark.parametrize(
    "until",
    [
        {"date": "2026-02-30", "time": "18:00", "time_zone": ZONE},
        {"date": "2026-11-20", "time": "18:00", "time_zone": "Synthetic/Secret"},
        {"date": "2026-11-20", "time": "18:00", "time_zone": ZONE, "extra": 1},
        {"date": "2026-11-20", "time_zone": ZONE},
        "2026-11-20T18:00:00+00:00",
    ],
    ids=["no-such-day", "unknown-zone", "an-extra-key", "a-missing-key", "not-a-mapping"],
)
def test_an_instant_that_is_not_the_deadline_shape_is_refused(store: Store, until: object) -> None:
    task_id = make_task(store, minutes=-30)
    refused("invalid_snooze", lambda: snooze(store, task_id, until=until))
    assert pending(store, task_id)[0] == ("due", after(-30))


def test_a_task_that_has_ended_is_refused(store: Store) -> None:
    task_id = make_task(store, minutes=-30)
    core.change_state(store, task_id, "done", actor="owner")
    refused("task_ended", lambda: snooze(store, task_id, minutes=60))


@pytest.mark.parametrize("task_id", ["t99", None], ids=["beyond-every-id", "not-text"])
def test_an_unknown_task_is_refused(store: Store, task_id: object) -> None:
    make_task(store, minutes=-30)
    refused("unknown_task", lambda: snooze(store, task_id, minutes=60))


def test_a_snooze_with_nothing_due_before_it_changes_nothing(store: Store) -> None:
    task_id = make_task(store, minutes=120)
    rows = store.reminders(task_id)
    assert snooze(store, task_id, minutes=5).changed is False
    assert store.reminders(task_id) == rows
    assert store.request_key("agent", KEY) is not None


def test_the_same_key_and_the_same_request_answers_the_first_answer(store: Store) -> None:
    task_id = make_task(store, minutes=120)
    assert snooze(store, task_id, minutes=90).changed is True
    rows = store.reminders(task_id)
    assert snooze(store, task_id, minutes=90).changed is False
    assert store.reminders(task_id) == rows


def test_the_same_key_with_a_different_request_is_refused(store: Store) -> None:
    task_id = make_task(store, minutes=120)
    snooze(store, task_id, minutes=90)
    refused("key_reused", lambda: snooze(store, task_id, minutes=120))
    snooze(store, task_id, until=instant("2026-11-20 17:30"), key="run-4d:step-2")
    refused(
        "key_reused",
        lambda: snooze(store, task_id, until=instant("2026-11-20 17:45"), key="run-4d:step-2"),
    )


def test_a_replay_is_honoured_after_the_instant_has_passed(
    store: Store,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    task_id = make_task(store, minutes=120)
    until = instant("2026-11-20 17:30")
    assert snooze(store, task_id, until=until).changed is True
    monkeypatch.setattr(clock, "now", lambda: after(600))
    assert snooze(store, task_id, until=until).changed is False


def test_a_snooze_moves_no_deadline_no_work_time_and_writes_no_audit_row(store: Store) -> None:
    task_id = make_task(store, minutes=120)
    before = store.task(task_id)
    snooze(store, task_id, minutes=90)
    assert store.task(task_id) == before
    assert [(row.action, row.actor) for row in store.audit(task_id)] == [("create", "owner")]


def test_a_snooze_reads_the_clock_once(store: Store, monkeypatch: pytest.MonkeyPatch) -> None:
    task_id = make_task(store, minutes=120)
    ticker = Ticker()
    monkeypatch.setattr(clock, "now", ticker.now)
    snooze(store, task_id, minutes=90)
    assert ticker.reads == 1


def test_the_core_call_refuses_a_client_it_does_not_know(store: Store) -> None:
    task_id = make_task(store, minutes=120)
    with pytest.raises(core.CoreError) as raised:
        core.snooze_reminders_once(
            store,
            task_id,
            wait=90,
            client="hermes",
            key=KEY,
            request={"tool": "snooze_task", "id": task_id, "minutes": 90, "until": None},
        )
    assert raised.value.code == "invalid_client"


@pytest.mark.parametrize(
    "wait",
    ["60", datetime(2026, 11, 20, 18, 0)],
    ids=["text", "a-naive-instant"],
)
def test_the_core_call_refuses_a_wait_that_is_not_minutes_or_a_utc_instant(
    store: Store,
    wait: object,
) -> None:
    task_id = make_task(store, minutes=120)
    with pytest.raises(core.CoreError) as raised:
        core.snooze_reminders_once(
            store,
            task_id,
            wait=wait,
            client="agent",
            key=KEY,
            request={"tool": "snooze_task", "id": task_id, "minutes": None, "until": None},
        )
    assert raised.value.code == "invalid_snooze"


def test_a_request_key_that_is_not_one_to_two_hundred_characters_is_refused(store: Store) -> None:
    task_id = make_task(store, minutes=120)
    refused("invalid_key", lambda: snooze(store, task_id, minutes=90, key=""))


def test_a_reminder_already_queued_for_hermes_is_snoozed_too(store: Store) -> None:
    task_id = make_task(store, minutes=-30)
    queued = [row for row in store.reminders(task_id) if row.fire_at <= NOW]
    with store.transaction():
        store.queue_post(
            task_id,
            tuple(row.id for row in queued),
            key=SECRET,
            kind="late",
            missed=0,
            at=NOW,
        )
    assert snooze(store, task_id, minutes=60).changed is True
    assert sends.claim_sends(store, zone=ZONE) == ()


def test_a_reminder_exactly_at_the_target_is_not_counted_as_replaced(store: Store) -> None:
    """The row at the target decides neither the replacement's kind nor `changed`.

    The deadline row sits exactly at the target and is a `due`, while the last reminder strictly
    earlier than it is the `before` an hour ahead. So the one planted row's kind says which
    comparison chose it, whatever the store went on to void.
    """
    task_id = make_task(store, minutes=120)
    assert snooze(store, task_id, minutes=120).changed is True
    planted = store.reminders(task_id)[-1]
    assert (planted.kind, planted.fire_at, planted.voided_at, planted.sent_at) == (
        "before",
        after(120),
        None,
        None,
    )
    voided = [row for row in store.reminders(task_id) if row.voided_at is not None]
    assert [(row.kind, row.fire_at) for row in voided] == [("before", after(60))]


def test_a_snooze_to_the_one_reminder_ahead_of_it_changes_nothing(store: Store) -> None:
    """Nothing is strictly earlier than the target, so there is nothing to replace at all."""
    task_id = make_task(store, minutes=120)
    rows = store.reminders(task_id)
    assert snooze(store, task_id, minutes=60).changed is False
    assert store.reminders(task_id) == rows


def test_a_snooze_at_a_later_clock_still_moves_no_task_row(
    store: Store,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The task row and its audit stand still even when the snooze runs at another instant."""
    task_id = make_task(store, minutes=120)
    before = store.task(task_id)
    monkeypatch.setattr(clock, "now", lambda: after(10))
    assert snooze(store, task_id, minutes=90).changed is True
    assert store.task(task_id) == before
    assert [(row.action, row.actor) for row in store.audit(task_id)] == [("create", "owner")]
    assert pending(store, task_id)[0] == ("before", after(100))
