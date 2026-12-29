from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Protocol
from zoneinfo import ZoneInfo

from docket import domain
from docket.deadlines import Deadline, WorkTime

DONE_PREFIX = "Done: "
KIND_MESSAGE = "invalid calendar kind"
EVENT_MESSAGE = "invalid calendar event"


class CalendarPlanError(ValueError):
    pass


class Plannable(Protocol):
    @property
    def state(self) -> str: ...

    @property
    def title(self) -> str: ...

    @property
    def deadline(self) -> Deadline | None: ...

    @property
    def work(self) -> WorkTime | None: ...


class Linked(Protocol):
    @property
    def kind(self) -> str: ...

    @property
    def title(self) -> str: ...

    @property
    def zone(self) -> str: ...

    @property
    def day(self) -> date | None: ...

    @property
    def start(self) -> datetime | None: ...

    @property
    def end(self) -> datetime | None: ...


def _shape_ok(day: date | None, start: datetime | None, end: datetime | None) -> bool:
    has_day = day is not None
    has_times = start is not None or end is not None
    if has_day == has_times:
        return False
    if has_day:
        return True
    if start is None or end is None:
        return False
    if start.tzinfo is not UTC or end.tzinfo is not UTC or end <= start:
        return False
    return True


@dataclass(frozen=True)
class DesiredEvent:
    kind: str
    title: str
    zone: str
    day: date | None
    start: datetime | None
    end: datetime | None

    def __post_init__(self) -> None:
        if self.kind not in domain.CALENDAR_KINDS:
            raise CalendarPlanError(KIND_MESSAGE)
        if not _shape_ok(self.day, self.start, self.end):
            raise CalendarPlanError(EVENT_MESSAGE)


@dataclass(frozen=True)
class Operation:
    action: str
    kind: str
    event: DesiredEvent | None


def _title_for(task: Plannable) -> str:
    if task.state == "done":
        return DONE_PREFIX + task.title
    return task.title


def _deadline_event(deadline: Deadline, title: str) -> DesiredEvent:
    if not deadline.time_given:
        day = deadline.at.astimezone(ZoneInfo(deadline.zone)).date()
        return DesiredEvent("deadline", title, deadline.zone, day, None, None)
    end = deadline.at + timedelta(minutes=domain.DEADLINE_EVENT_MINUTES)
    return DesiredEvent("deadline", title, deadline.zone, None, deadline.at, end)


def _work_event(work: WorkTime, title: str) -> DesiredEvent:
    return DesiredEvent("work", title, work.zone, None, work.start, work.end)


def plan_events(task: Plannable) -> tuple[DesiredEvent, ...]:
    if task.state == "cancelled" or (task.deadline is None and task.work is None):
        return ()
    title = _title_for(task)
    events: list[DesiredEvent] = []
    if task.deadline is not None:
        events.append(_deadline_event(task.deadline, title))
    if task.work is not None:
        events.append(_work_event(task.work, title))
    return tuple(events)


def _differs(event: DesiredEvent, link: Linked) -> bool:
    return (
        event.title != link.title
        or event.zone != link.zone
        or event.day != link.day
        or event.start != link.start
        or event.end != link.end
    )


def plan_operations(task: Plannable, links: Sequence[Linked]) -> tuple[Operation, ...]:
    desired = {event.kind: event for event in plan_events(task)}
    held: dict[str, Linked] = {}
    for link in links:
        if link.kind in domain.CALENDAR_KINDS:
            held[link.kind] = link
    operations: list[Operation] = []
    for kind in domain.CALENDAR_KINDS:
        event = desired.get(kind)
        link = held.get(kind)
        if event is not None and link is None:
            operations.append(Operation("insert", kind, event))
        elif event is None and link is not None:
            operations.append(Operation("delete", kind, None))
        elif event is not None and link is not None and _differs(event, link):
            operations.append(Operation("patch", kind, event))
    return tuple(operations)
