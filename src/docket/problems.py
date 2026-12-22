"""What is wrong, decided from stored state alone. Reads no time, opens no store, holds no text."""

from dataclasses import dataclass
from datetime import datetime, timedelta

from docket import domain
from docket.store import LoopStatus, QueuedSends

PROBLEM_CODES: tuple[str, ...] = (
    "loop_stopped",
    "reminders_failing",
    "digest_failing",
    "tasks_skipped",
    "sends_queued",
)


@dataclass(frozen=True)
class Problem:
    code: str
    count: int = 0
    ids: tuple[str, ...] = ()
    at: datetime | None = None


def loop_stale(status: LoopStatus, now: datetime) -> bool:
    return now - status.pass_at > timedelta(minutes=domain.LOOP_STALE_MINUTES)


def find_problems(
    status: LoopStatus | None, queue: QueuedSends, now: datetime
) -> tuple[Problem, ...]:
    found: list[Problem] = []
    if status is not None and loop_stale(status, now):
        found.append(Problem("loop_stopped"))
    if status is not None and status.reminders_failures >= domain.FAILING_PASSES_ALERT:
        found.append(Problem("reminders_failing", count=status.reminders_failures))
    if status is not None and status.digest_failures >= domain.FAILING_PASSES_ALERT:
        found.append(Problem("digest_failing", count=status.digest_failures))
    if status is not None and status.skipped:
        found.append(Problem("tasks_skipped", ids=status.skipped))
    if queue.oldest_queued_at is not None and now - queue.oldest_queued_at > timedelta(
        minutes=domain.QUEUE_STALE_MINUTES
    ):
        found.append(
            Problem("sends_queued", count=queue.posts + queue.digests, at=queue.oldest_queued_at)
        )
    return tuple(found)
