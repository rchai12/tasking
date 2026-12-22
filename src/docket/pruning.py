"""The daily job that prunes the links and retry keys of tasks ended more than a year ago."""

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import cast
from zoneinfo import ZoneInfo

from docket import clock, domain
from docket.reminders import Stop
from docket.store import Store, StoreError, Task

PRUNE_SECONDS = 300


@dataclass(frozen=True)
class PruneResult:
    day: date
    links: int
    keys: int
    skipped: tuple[str, ...] = ()


def cutoff(now: datetime) -> datetime:
    return now - timedelta(days=domain.PRUNE_AFTER_DAYS)


def home_day(now: datetime, zone: str) -> date:
    return now.astimezone(ZoneInfo(zone)).date()


def prune(store: Store, *, zone: str, now: datetime) -> PruneResult:
    before = cutoff(now)
    day = home_day(now, zone)
    links = 0
    keys = 0
    skipped: list[str] = []
    for task_id in store.ended_task_ids():
        try:
            task = cast(Task, store.task(task_id))
            if task.updated_at >= before:
                continue
            with store.transaction():
                pruned = store.prune_task(task_id, at=now)
            links += pruned.links
            keys += pruned.keys
        except StoreError:
            skipped.append(task_id)
    with store.transaction():
        store.record_prune(day, at=now, links=links, keys=keys)
    return PruneResult(day=day, links=links, keys=keys, skipped=tuple(skipped))


def prune_due(store: Store, *, zone: str) -> PruneResult | None:
    now = clock.now()
    if store.prune_run(home_day(now, zone)) is not None:
        return None
    return prune(store, zone=zone, now=now)


def run_prunes(store: Store, *, zone: str, stop: Stop) -> int:
    passes = 0
    while not stop.is_set():
        prune_due(store, zone=zone)
        passes += 1
        if stop.wait(PRUNE_SECONDS):
            return passes
    return passes
