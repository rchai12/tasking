"""Phase 5i: the daily job prunes the links and keys of tasks ended more than a year ago."""

from datetime import UTC, date, datetime, timedelta

import pytest

from docket import clock, pruning
from docket.pruning import PruneResult
from docket.store import PruneRun, Store
from tests.loop_cases import Ticker
from tests.support import fixed_times
from tests.support import store as store

MARK = "Phase 5i given test: remove this marker"
NOW = datetime(2026, 12, 22, 16, tzinfo=UTC)
CUTOFF = datetime(2025, 12, 22, 16, tzinfo=UTC)
OLD = CUTOFF - timedelta(seconds=1)
DAY = date(2026, 12, 22)
ZONE = "UTC"
NY = "America/New_York"
GMAIL = {"provider": "gmail", "message_id": "synthetic-id", "link": "https://mail.example/1"}


def add(opened: Store, state: str, at: datetime) -> str:
    """One task in `state` last changed at `at`, with one link and one retry key."""
    with opened.transaction():
        task = opened.insert_task(
            title=f"Synthetic {state} task",
            state=state,
            deadline=None,
            work=None,
            source="owner",
            provider=None,
            message_id=None,
            link=None,
            at=at,
        )
        link = opened.insert_link(task.id, at=at, **GMAIL)
        opened.insert_request_key(
            client="email",
            key=f"{task.id}-k",
            request={},
            task_id=task.id,
            link_id=link.id,
            at=at,
        )
    return task.id


def rows(opened: Store, task_id: str) -> tuple[int, bool]:
    return len(opened.links(task_id)), opened.request_key("email", f"{task_id}-k") is not None


@pytest.mark.xfail(reason=MARK, strict=True)
def test_a_task_ended_more_than_a_year_ago_loses_its_links_and_keys(store: Store) -> None:
    task_id = add(store, "done", OLD)
    assert pruning.prune(store, zone=ZONE, now=NOW) == PruneResult(day=DAY, links=1, keys=1)
    assert rows(store, task_id) == (0, False)


@pytest.mark.xfail(reason=MARK, strict=True)
def test_a_task_ended_exactly_a_year_ago_keeps_its_rows(store: Store) -> None:
    task_id = add(store, "done", CUTOFF)
    assert pruning.prune(store, zone=ZONE, now=NOW) == PruneResult(day=DAY, links=0, keys=0)
    assert rows(store, task_id) == (1, True)


@pytest.mark.xfail(reason=MARK, strict=True)
@pytest.mark.parametrize("state", ["open", "in_progress"], ids=["open", "in-progress"])
def test_an_open_task_keeps_its_rows_however_old(store: Store, state: str) -> None:
    task_id = add(store, state, datetime(2020, 1, 1, tzinfo=UTC))
    assert pruning.prune(store, zone=ZONE, now=NOW) == PruneResult(day=DAY, links=0, keys=0)
    assert rows(store, task_id) == (1, True)


@pytest.mark.xfail(reason=MARK, strict=True)
def test_the_task_rows_themselves_are_never_removed(store: Store) -> None:
    task_id = add(store, "done", OLD)
    before = store.task(task_id)
    pruning.prune(store, zone=ZONE, now=NOW)
    assert store.task(task_id) == before
    assert [task.id for task in store.tasks()] == [task_id]


@pytest.mark.xfail(reason=MARK, strict=True)
def test_a_task_with_a_bad_stored_time_is_skipped_and_named_while_the_others_are_pruned(
    store: Store,
) -> None:
    first = add(store, "done", OLD)
    bad = add(store, "done", OLD)
    last = add(store, "cancelled", OLD)
    store._connection.execute(
        "UPDATE tasks SET updated_at = 'synthetic-invalid' WHERE number = ?", (int(bad[1:]),)
    )
    assert pruning.prune(store, zone=ZONE, now=NOW) == PruneResult(
        day=DAY, links=2, keys=2, skipped=(bad,)
    )
    assert rows(store, first) == (0, False)
    assert rows(store, last) == (0, False)
    assert rows(store, bad) == (1, True)


@pytest.mark.xfail(reason=MARK, strict=True)
def test_the_run_is_recorded_with_the_home_day_and_the_counts(store: Store) -> None:
    add(store, "done", OLD)
    result = pruning.prune(store, zone=NY, now=datetime(2026, 12, 22, 2, tzinfo=UTC))
    assert result == PruneResult(day=date(2026, 12, 21), links=1, keys=1)
    assert store.prune_run(date(2026, 12, 21)) == PruneRun(
        day=date(2026, 12, 21), at=datetime(2026, 12, 22, 2, tzinfo=UTC), links=1, keys=1
    )


@pytest.mark.xfail(reason=MARK, strict=True)
def test_a_run_with_nothing_to_prune_is_still_recorded(store: Store) -> None:
    assert pruning.prune(store, zone=ZONE, now=NOW) == PruneResult(day=DAY, links=0, keys=0)
    assert store.prune_run(DAY) == PruneRun(day=DAY, at=NOW, links=0, keys=0)


@pytest.mark.xfail(reason=MARK, strict=True)
def test_prune_due_runs_once_a_home_day(store: Store, monkeypatch: pytest.MonkeyPatch) -> None:
    add(store, "done", OLD)
    fixed_times(monkeypatch, "2026-12-22T16:00:00+00:00", "2026-12-22T18:00:00+00:00")
    assert pruning.prune_due(store, zone=ZONE) == PruneResult(day=DAY, links=1, keys=1)
    assert pruning.prune_due(store, zone=ZONE) is None
    assert store.prune_run(DAY) == PruneRun(day=DAY, at=NOW, links=1, keys=1)


@pytest.mark.xfail(reason=MARK, strict=True)
def test_prune_due_runs_again_on_a_new_home_day(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    add(store, "done", OLD)
    fixed_times(monkeypatch, "2026-12-22T16:00:00+00:00", "2026-12-23T16:00:00+00:00")
    assert pruning.prune_due(store, zone=ZONE) == PruneResult(day=DAY, links=1, keys=1)
    assert pruning.prune_due(store, zone=ZONE) == PruneResult(
        day=date(2026, 12, 23), links=0, keys=0
    )


@pytest.mark.xfail(reason=MARK, strict=True)
def test_run_prunes_runs_a_pass_until_the_stop_is_set(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    add(store, "done", OLD)
    ticker = Ticker(2, moment=datetime(2026, 12, 22, 23, 59, tzinfo=UTC))
    monkeypatch.setattr(clock, "now", ticker.now)
    assert pruning.run_prunes(store, zone=ZONE, stop=ticker) == 2
    assert ticker.waits == [pruning.PRUNE_SECONDS, pruning.PRUNE_SECONDS]
    assert ticker.reads == 2
    assert [run.day for run in (store.prune_run(DAY), store.prune_run(date(2026, 12, 23)))] == [
        DAY,
        date(2026, 12, 23),
    ]


@pytest.mark.xfail(reason=MARK, strict=True)
def test_run_prunes_with_a_stop_already_set_runs_no_pass(
    store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    add(store, "done", OLD)
    ticker = Ticker(0)
    monkeypatch.setattr(clock, "now", ticker.now)
    assert pruning.run_prunes(store, zone=ZONE, stop=ticker) == 0
    assert (ticker.reads, store.prune_run(DAY)) == (0, None)
