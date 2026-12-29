"""Phase 7b: the pure calendar planner.

A task becomes at most two desired events, deadline first, and those events are compared with
the last written values. Nothing here queues a write or speaks to Google.

The new names do not exist yet, so each test reaches them inside its body and carries the marker.
"""

import builtins
import copy
import sqlite3
from dataclasses import FrozenInstanceError, dataclass
from datetime import UTC, date, datetime, timedelta, timezone

import pytest

from docket import clock, config, ids, store
from docket.deadlines import Deadline, WorkTime

MARK = "Phase 7b given test: remove this marker"
ZONE = "America/New_York"
OTHER_ZONE = "America/Chicago"
TITLE = "Synthetic calendar task"
DONE_TITLE = "Done: Synthetic calendar task"
DAY = date(2026, 11, 20)
NEXT_DAY = date(2026, 11, 21)
DST_DAY = date(2026, 3, 7)
DEADLINE_AT = datetime(2026, 11, 20, 22, 0, tzinfo=UTC)
DEADLINE_END = datetime(2026, 11, 20, 22, 30, tzinfo=UTC)
LATE_SAME_DAY = datetime(2026, 11, 21, 2, 0, tzinfo=UTC)
DST_AT = datetime(2026, 3, 8, 4, 30, tzinfo=UTC)
WORK_AT = datetime(2026, 11, 20, 14, 0, tzinfo=UTC)
WORK_END = datetime(2026, 11, 20, 15, 30, tzinfo=UTC)
EARLIER_START = datetime(2026, 11, 20, 21, 0, tzinfo=UTC)
LATER_END = datetime(2026, 11, 20, 23, 0, tzinfo=UTC)
OFFSET = timezone(timedelta(hours=-5))
OFFSET_START = datetime(2026, 11, 20, 17, 0, tzinfo=OFFSET)
OFFSET_END = datetime(2026, 11, 20, 17, 30, tzinfo=OFFSET)
NAIVE_END = datetime(2026, 11, 20, 22, 30)
# 05:00Z on the 21st is still the 20th in Chicago and already the 21st in New York.
CHICAGO_SPLIT = datetime(2026, 11, 21, 5, 0, tzinfo=UTC)
NY_NEXT_DAY = date(2026, 11, 21)


@dataclass(frozen=True)
class FakeTask:
    state: str
    title: str
    deadline: Deadline | None
    work: WorkTime | None


@dataclass(frozen=True)
class FakeLink:
    kind: str
    title: str
    zone: str
    day: date | None
    start: datetime | None
    end: datetime | None


def date_only() -> Deadline:
    return Deadline(DEADLINE_AT, ZONE, False)


def timed_deadline() -> Deadline:
    return Deadline(DEADLINE_AT, ZONE, True)


def work_time() -> WorkTime:
    return WorkTime(WORK_AT, 90, ZONE)


def task(
    *,
    state: str = "open",
    title: str = TITLE,
    deadline: Deadline | None = None,
    work: WorkTime | None = None,
) -> FakeTask:
    return FakeTask(state, title, deadline, work)


def all_day_event(plan, *, title: str = TITLE, zone: str = ZONE, day: date = DAY):
    return plan.DesiredEvent("deadline", title, zone, day, None, None)


def timed_event(plan, *, title: str = TITLE, zone: str = ZONE):
    return plan.DesiredEvent("deadline", title, zone, None, DEADLINE_AT, DEADLINE_END)


def work_event(plan, *, title: str = TITLE, zone: str = ZONE):
    return plan.DesiredEvent("work", title, zone, None, WORK_AT, WORK_END)


def link_of(event) -> FakeLink:
    return FakeLink(event.kind, event.title, event.zone, event.day, event.start, event.end)


@pytest.mark.xfail(strict=True, reason=MARK)
def test_a_task_with_no_deadline_and_no_work_wants_no_event() -> None:
    from docket import calendar_plan

    assert calendar_plan.plan_events(task()) == ()
    assert calendar_plan.DONE_PREFIX == "Done: "
    assert calendar_plan.KIND_MESSAGE == "invalid calendar kind"
    assert calendar_plan.EVENT_MESSAGE == "invalid calendar event"
    assert issubclass(calendar_plan.CalendarPlanError, ValueError)


@pytest.mark.xfail(strict=True, reason=MARK)
def test_a_deadline_with_no_time_given_is_an_all_day_event_on_its_local_date() -> None:
    from docket import calendar_plan

    planned = calendar_plan.plan_events(task(deadline=date_only()))
    assert planned == (all_day_event(calendar_plan),)
    event = planned[0]
    with pytest.raises(FrozenInstanceError):
        event.kind = "work"


@pytest.mark.xfail(strict=True, reason=MARK)
def test_the_local_date_of_an_all_day_event_follows_the_deadlines_own_zone() -> None:
    from docket import calendar_plan

    late = Deadline(LATE_SAME_DAY, ZONE, False)
    assert calendar_plan.plan_events(task(deadline=late)) == (all_day_event(calendar_plan),)
    dst = Deadline(DST_AT, ZONE, False)
    planned = calendar_plan.plan_events(task(deadline=dst))
    assert planned == (all_day_event(calendar_plan, day=DST_DAY),)


@pytest.mark.xfail(strict=True, reason=MARK)
def test_a_deadline_with_a_time_is_a_thirty_minute_timed_event() -> None:
    from docket import calendar_plan

    planned = calendar_plan.plan_events(task(deadline=timed_deadline()))
    assert planned == (timed_event(calendar_plan),)


@pytest.mark.xfail(strict=True, reason=MARK)
def test_a_work_time_is_a_timed_event_of_its_own_length() -> None:
    from docket import calendar_plan

    assert calendar_plan.plan_events(task(work=work_time())) == (work_event(calendar_plan),)


@pytest.mark.xfail(strict=True, reason=MARK)
def test_a_task_with_both_wants_the_deadline_event_first() -> None:
    from docket import calendar_plan

    both = task(deadline=date_only(), work=work_time())
    expected = (all_day_event(calendar_plan), work_event(calendar_plan))
    assert calendar_plan.plan_events(both) == expected
    started = task(state="in_progress", deadline=date_only(), work=work_time())
    assert calendar_plan.plan_events(started) == expected


@pytest.mark.xfail(strict=True, reason=MARK)
def test_a_done_task_keeps_its_events_with_done_in_front_of_the_title() -> None:
    from docket import calendar_plan

    done = task(state="done", deadline=date_only(), work=work_time())
    assert calendar_plan.plan_events(done) == (
        all_day_event(calendar_plan, title=DONE_TITLE),
        work_event(calendar_plan, title=DONE_TITLE),
    )
    stale = link_of(all_day_event(calendar_plan))
    planned = calendar_plan.plan_operations(task(state="done", deadline=date_only()), (stale,))
    patched = all_day_event(calendar_plan, title=DONE_TITLE)
    assert planned == (calendar_plan.Operation("patch", "deadline", patched),)


@pytest.mark.xfail(strict=True, reason=MARK)
def test_a_cancelled_task_wants_no_event_at_all() -> None:
    from docket import calendar_plan

    cancelled = task(state="cancelled", deadline=date_only(), work=work_time())
    assert calendar_plan.plan_events(cancelled) == ()


@pytest.mark.xfail(strict=True, reason=MARK)
@pytest.mark.parametrize(
    "fields",
    [
        ("deadline", TITLE, ZONE, None, None, None),
        ("deadline", TITLE, ZONE, DAY, DEADLINE_AT, DEADLINE_END),
        ("deadline", TITLE, ZONE, None, DEADLINE_AT, None),
        ("deadline", TITLE, ZONE, None, DEADLINE_AT, DEADLINE_AT),
        ("deadline", TITLE, ZONE, None, DEADLINE_END, DEADLINE_AT),
        ("deadline", TITLE, ZONE, None, datetime(2026, 11, 20, 22, 0), DEADLINE_END),
        ("deadline", TITLE, ZONE, None, OFFSET_START, OFFSET_END),
        ("deadline", TITLE, ZONE, None, DEADLINE_AT, OFFSET_END),
        ("deadline", TITLE, ZONE, None, DEADLINE_AT, NAIVE_END),
        ("deadline", TITLE, ZONE, None, OFFSET_START, DEADLINE_END),
        ("deadline", TITLE, ZONE, None, None, DEADLINE_END),
    ],
    ids=[
        "neither",
        "both",
        "no-end",
        "empty",
        "backwards",
        "naive",
        "offset",
        "end-offset",
        "end-naive",
        "start-offset",
        "no-start",
    ],
)
def test_an_event_is_either_all_day_or_timed_and_never_empty(fields: tuple) -> None:
    from docket import calendar_plan

    with pytest.raises(calendar_plan.CalendarPlanError) as raised:
        calendar_plan.DesiredEvent(*fields)
    assert str(raised.value) == "invalid calendar event"
    assert raised.value.__cause__ is None


@pytest.mark.xfail(strict=True, reason=MARK)
def test_an_event_of_an_unknown_kind_is_refused() -> None:
    from docket import calendar_plan

    with pytest.raises(calendar_plan.CalendarPlanError) as raised:
        calendar_plan.DesiredEvent("reminder", TITLE, ZONE, DAY, None, None)
    assert str(raised.value) == "invalid calendar kind"
    assert raised.value.__cause__ is None


@pytest.mark.xfail(strict=True, reason=MARK)
def test_an_event_with_no_link_is_an_insert() -> None:
    from docket import calendar_plan

    planned = calendar_plan.plan_operations(task(deadline=date_only()), ())
    event = all_day_event(calendar_plan)
    assert planned == (calendar_plan.Operation("insert", "deadline", event),)
    with pytest.raises(FrozenInstanceError):
        planned[0].action = "patch"


@pytest.mark.xfail(strict=True, reason=MARK)
def test_a_link_with_no_event_is_a_delete_and_carries_no_event() -> None:
    from docket import calendar_plan

    held = FakeLink("deadline", TITLE, ZONE, DAY, None, None)
    planned = calendar_plan.plan_operations(task(state="cancelled", deadline=date_only()), (held,))
    assert planned == (calendar_plan.Operation("delete", "deadline", None),)
    leftover = FakeLink("work", TITLE, ZONE, None, WORK_AT, WORK_END)
    remaining = calendar_plan.plan_operations(task(deadline=date_only()), (leftover,))
    assert remaining == (
        calendar_plan.Operation("insert", "deadline", all_day_event(calendar_plan)),
        calendar_plan.Operation("delete", "work", None),
    )


@pytest.mark.xfail(strict=True, reason=MARK)
@pytest.mark.parametrize("kind", ["deadline", "timed", "work"], ids=["deadline", "timed", "work"])
def test_nothing_is_planned_when_the_link_already_matches(kind: str) -> None:
    from docket import calendar_plan

    if kind == "work":
        event = work_event(calendar_plan)
        held_task = task(work=work_time())
    elif kind == "timed":
        event = timed_event(calendar_plan)
        held_task = task(deadline=timed_deadline())
    else:
        event = all_day_event(calendar_plan)
        held_task = task(deadline=date_only())
    stranger = FakeLink("reminder", TITLE, ZONE, DAY, None, None)
    held = (link_of(event), stranger)
    assert calendar_plan.plan_operations(held_task, held) == ()


@pytest.mark.xfail(strict=True, reason=MARK)
@pytest.mark.parametrize(
    "held",
    [
        FakeLink("deadline", "Other synthetic title", ZONE, DAY, None, None),
        FakeLink("deadline", TITLE, OTHER_ZONE, DAY, None, None),
        FakeLink("deadline", TITLE, ZONE, NEXT_DAY, None, None),
        FakeLink("deadline", TITLE, ZONE, None, DEADLINE_AT, DEADLINE_END),
    ],
    ids=["title", "zone", "day", "timed"],
)
def test_a_link_that_differs_in_any_field_is_a_patch(held: FakeLink) -> None:
    from docket import calendar_plan

    planned = calendar_plan.plan_operations(task(deadline=date_only()), (held,))
    expected = calendar_plan.Operation("patch", "deadline", all_day_event(calendar_plan))
    assert planned == (expected,)


@pytest.mark.xfail(strict=True, reason=MARK)
@pytest.mark.parametrize(
    "held",
    [
        FakeLink("deadline", TITLE, ZONE, None, EARLIER_START, DEADLINE_END),
        FakeLink("deadline", TITLE, ZONE, None, DEADLINE_AT, LATER_END),
    ],
    ids=["start", "end"],
)
def test_a_timed_link_that_differs_in_start_or_end_is_a_patch(held: FakeLink) -> None:
    from docket import calendar_plan

    planned = calendar_plan.plan_operations(task(deadline=timed_deadline()), (held,))
    expected = calendar_plan.Operation("patch", "deadline", timed_event(calendar_plan))
    assert planned == (expected,)


@pytest.mark.xfail(strict=True, reason=MARK)
@pytest.mark.parametrize(
    "held",
    [
        FakeLink("work", "Other synthetic title", ZONE, None, WORK_AT, WORK_END),
        FakeLink("work", TITLE, OTHER_ZONE, None, WORK_AT, WORK_END),
        FakeLink("work", TITLE, ZONE, None, EARLIER_START, WORK_END),
        FakeLink("work", TITLE, ZONE, None, WORK_AT, LATER_END),
    ],
    ids=["title", "zone", "start", "end"],
)
def test_a_work_link_that_differs_is_a_patch(held: FakeLink) -> None:
    from docket import calendar_plan

    planned = calendar_plan.plan_operations(task(work=work_time()), (held,))
    expected = calendar_plan.Operation("patch", "work", work_event(calendar_plan))
    assert planned == (expected,)


@pytest.mark.xfail(strict=True, reason=MARK)
def test_the_operations_come_deadline_first_and_one_per_kind() -> None:
    from docket import calendar_plan

    both = task(deadline=date_only(), work=work_time())
    planned = calendar_plan.plan_operations(both, ())
    assert planned == (
        calendar_plan.Operation("insert", "deadline", all_day_event(calendar_plan)),
        calendar_plan.Operation("insert", "work", work_event(calendar_plan)),
    )
    held = (link_of(work_event(calendar_plan)), link_of(all_day_event(calendar_plan)))
    cancelled = task(state="cancelled", deadline=date_only(), work=work_time())
    assert calendar_plan.plan_operations(cancelled, held) == (
        calendar_plan.Operation("delete", "deadline", None),
        calendar_plan.Operation("delete", "work", None),
    )


@pytest.mark.xfail(strict=True, reason=MARK)
@pytest.mark.parametrize(
    "case",
    ["deadline", "work", "chicago-date", "chicago-timed"],
    ids=["deadline", "work", "chicago-date", "chicago-timed"],
)
def test_each_event_keeps_the_zone_it_was_given(case: str) -> None:
    from docket import calendar_plan

    if case == "deadline":
        deadline = Deadline(DEADLINE_AT, OTHER_ZONE, False)
        planned = calendar_plan.plan_events(task(deadline=deadline))
        assert planned == (all_day_event(calendar_plan, zone=OTHER_ZONE),)
        return
    if case == "chicago-date":
        deadline = Deadline(CHICAGO_SPLIT, OTHER_ZONE, False)
        planned = calendar_plan.plan_events(task(deadline=deadline))
        chicago = all_day_event(calendar_plan, zone=OTHER_ZONE, day=DAY)
        assert planned == (chicago,)
        assert planned[0].day != NY_NEXT_DAY
        return
    if case == "chicago-timed":
        deadline = Deadline(DEADLINE_AT, OTHER_ZONE, True)
        planned = calendar_plan.plan_events(task(deadline=deadline))
        assert planned == (timed_event(calendar_plan, zone=OTHER_ZONE),)
        return
    mixed = task(deadline=date_only(), work=WorkTime(WORK_AT, 90, OTHER_ZONE))
    planned = calendar_plan.plan_events(mixed)
    assert planned == (all_day_event(calendar_plan), work_event(calendar_plan, zone=OTHER_ZONE))


@pytest.mark.xfail(strict=True, reason=MARK)
@pytest.mark.parametrize("order", ["last-matches", "last-differs"])
def test_when_two_links_share_a_kind_the_last_one_is_compared(order: str) -> None:
    from docket import calendar_plan

    event = all_day_event(calendar_plan)
    matched = link_of(event)
    stale = FakeLink("deadline", "Other synthetic title", ZONE, DAY, None, None)
    held = (stale, matched) if order == "last-matches" else (matched, stale)
    planned = calendar_plan.plan_operations(task(deadline=date_only()), held)
    if order == "last-matches":
        assert planned == ()
        return
    expected = calendar_plan.Operation("patch", "deadline", event)
    assert planned == (expected,)


@pytest.mark.xfail(strict=True, reason=MARK)
def test_planning_reads_no_clock_no_ids_and_no_store(monkeypatch, capsys) -> None:
    from docket import calendar_plan

    class UnexpectedRead(Exception):
        pass

    def fail(*args, **kwargs):
        raise UnexpectedRead

    monkeypatch.setattr(builtins, "open", fail)
    monkeypatch.setattr(clock, "now", fail)
    monkeypatch.setattr(ids, "new_id", fail)
    monkeypatch.setattr(config, "get_settings", fail)
    monkeypatch.setattr(sqlite3, "connect", fail)
    monkeypatch.setattr(store.Store, "__init__", fail)
    held = task(deadline=date_only(), work=work_time())
    before = copy.deepcopy(held)
    first = calendar_plan.plan_events(held)
    second = calendar_plan.plan_events(held)
    assert first == second
    assert first == (all_day_event(calendar_plan), work_event(calendar_plan))
    operations = calendar_plan.plan_operations(held, ())
    assert operations == calendar_plan.plan_operations(held, ())
    assert held == before
    assert capsys.readouterr() == ("", "")
