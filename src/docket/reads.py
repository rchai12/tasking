"""Read-only task queries for the MCP read tools."""

import re
from dataclasses import dataclass
from datetime import date, datetime
from zoneinfo import ZoneInfo

from docket import clock, domain
from docket.problems import Problem, find_problems
from docket.store import LoopStatus, QueuedSends, Reminder, Store, Task
from docket.views import deadline_text, digest_heading, notice_text

STATUSES = ("open", "in_progress", "due", "overdue", "done", "cancelled")
PAGE_SIZE = 50
INVALID_STATUS = "invalid_status"
INVALID_CURSOR = "invalid_cursor"
UNKNOWN_TASK = "unknown_task"
POST = "post"
DIGEST = "digest"

_ID = re.compile(r"t[1-9][0-9]*")


class ReadRefused(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class TaskPage:
    tasks: tuple[Task, ...]
    next_after: str | None


@dataclass(frozen=True)
class TaskRecord:
    task: Task
    reminders: tuple[Reminder, ...]


def _matcher(status: str, zone: str):
    if status in ("due", "overdue"):
        now = clock.now()
        today = now.astimezone(ZoneInfo(zone)).date()

        def matches(task: Task) -> bool:
            if task.deadline is None:
                return False
            if status == "overdue":
                return task.deadline.at <= now
            return (
                now < task.deadline.at
                and task.deadline.at.astimezone(ZoneInfo(zone)).date() == today
            )

        return matches
    return lambda task: True


def list_tasks(store: Store, status: object, after: object, *, zone: str) -> TaskPage:
    if not isinstance(status, str) or status not in STATUSES:
        raise ReadRefused(INVALID_STATUS)
    cursor = 0
    if after is not None:
        if not isinstance(after, str) or _ID.fullmatch(after) is None:
            raise ReadRefused(INVALID_CURSOR)
        cursor = int(after[1:])
    states = domain.OPEN_STATES if status in ("due", "overdue") else (status,)
    matches = _matcher(status, zone)
    found = [task for task in store.tasks(states) if int(task.id[1:]) > cursor and matches(task)]
    page = found[:PAGE_SIZE]
    more = len(found) > PAGE_SIZE
    return TaskPage(tuple(page), page[-1].id if more else None)


def task_record(store: Store, task_id: object) -> TaskRecord:
    task = store.task(task_id) if isinstance(task_id, str) else None
    if task is None:
        raise ReadRefused(UNKNOWN_TASK)
    reminders = tuple(r for r in store.reminders(task.id) if r.voided_at is None)
    return TaskRecord(task, reminders)


@dataclass(frozen=True)
class DigestEntry:
    task_id: str
    title: str
    text: str


@dataclass(frozen=True)
class QueuedSend:
    kind: str
    id: str
    queued_at: datetime
    claimed_at: datetime | None
    task_id: str | None = None
    title: str | None = None
    text: str | None = None
    day: date | None = None
    heading: str | None = None
    lines: tuple[DigestEntry, ...] = ()


def _digest_lines(
    store: Store, task_ids: tuple[str, ...], *, zone: str, now: datetime
) -> tuple[DigestEntry, ...]:
    overdue = [store.task(task_id) for task_id in task_ids]
    chosen = [
        task for task in overdue if task.state in domain.OPEN_STATES and task.deadline is not None
    ]
    chosen.sort(key=lambda task: (task.deadline.at, int(task.id[1:])))
    return tuple(
        DigestEntry(task.id, task.title, "Was due " + deadline_text(task.deadline, zone, now))
        for task in chosen
    )


def queued_sends(store: Store, *, zone: str) -> tuple[QueuedSend, ...]:
    now = clock.now()
    found: list[tuple[datetime, int, int, QueuedSend]] = []
    for post in store.queued_posts():
        title = store.task(post.task_id).title
        found.append(
            (
                post.queued_at,
                1,
                int(post.id[1:]),
                QueuedSend(
                    kind=POST,
                    id=post.id,
                    queued_at=post.queued_at,
                    claimed_at=post.claimed_at,
                    task_id=post.task_id,
                    title=title,
                    text=notice_text(post.kind, post.missed),
                ),
            )
        )
    for digest in store.queued_digests():
        lines = _digest_lines(store, digest.task_ids, zone=zone, now=now)
        found.append(
            (
                digest.queued_at,
                0,
                int(digest.id[1:]),
                QueuedSend(
                    kind=DIGEST,
                    id=digest.id,
                    queued_at=digest.queued_at,
                    claimed_at=digest.claimed_at,
                    day=digest.day,
                    heading=digest_heading(len(lines)),
                    lines=lines,
                ),
            )
        )
    found.sort(key=lambda item: (item[0], item[1], item[2]))
    return tuple(item[3] for item in found)


@dataclass(frozen=True)
class StatusRecord:
    loop: LoopStatus | None
    queue: QueuedSends
    problems: tuple[Problem, ...]


def status_record(store: Store) -> StatusRecord:
    now = clock.now()
    loop = store.loop_status()
    queue = store.queued_sends()
    return StatusRecord(loop=loop, queue=queue, problems=find_problems(loop, queue, now))
