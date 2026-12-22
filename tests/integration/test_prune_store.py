"""Phase 5i: the store lists ended tasks, removes their links and keys, and records each run."""

import sqlite3
from datetime import UTC, date, datetime
from pathlib import Path

import pytest

from docket.deadlines import INSTANT_MESSAGE
from docket.schema import MIGRATIONS, SCHEMA_VERSION
from docket.store import (
    PRUNE_RUN_MESSAGE,
    TRANSACTION_MESSAGE,
    UNKNOWN_TASK_MESSAGE,
    Pruned,
    PruneRun,
    Store,
    StoreError,
)
from tests.support import path as path
from tests.support import store as store

MARK = "Phase 5i given test: remove this marker"
T0 = datetime(2026, 12, 22, 16, tzinfo=UTC)
LONG_AGO = datetime(2025, 11, 1, 12, tzinfo=UTC)
DAY = date(2026, 12, 22)
GMAIL = {"provider": "gmail", "message_id": "synthetic-id", "link": "https://mail.example/1"}


def add(opened: Store, state: str, at: datetime = LONG_AGO) -> str:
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
    return task.id


def add_rows(opened: Store, task_id: str, *, keys: int = 1, links: int = 1) -> None:
    """`links` follow-up links and `keys` retry keys, the first key naming the first link."""
    with opened.transaction():
        made = [opened.insert_link(task_id, at=LONG_AGO, **GMAIL).id for _ in range(links)]
        for number in range(keys):
            opened.insert_request_key(
                client="email",
                key=f"{task_id}-k{number}",
                request={"synthetic": number},
                task_id=task_id,
                link_id=made[0] if number == 0 and made else None,
                at=LONG_AGO,
            )


@pytest.mark.xfail(reason=MARK, strict=True)
def test_the_names() -> None:
    assert SCHEMA_VERSION == 8
    assert len(MIGRATIONS) == 8
    assert PRUNE_RUN_MESSAGE == "invalid prune run"


@pytest.mark.xfail(reason=MARK, strict=True)
def test_the_prune_table_holds_a_day_an_instant_and_two_counts(store: Store) -> None:
    columns = store._connection.execute("PRAGMA table_info(prune_runs)").fetchall()
    assert [column["name"] for column in columns] == ["day", "at", "links", "keys"]


@pytest.mark.xfail(reason=MARK, strict=True)
def test_a_prune_run_is_never_removed(store: Store, path: Path) -> None:
    with store.transaction():
        store.record_prune(DAY, at=T0, links=0, keys=0)
    raw = sqlite3.connect(path, isolation_level=None)
    with pytest.raises(sqlite3.IntegrityError, match="prune runs are never removed"):
        raw.execute("DELETE FROM prune_runs")


@pytest.mark.xfail(reason=MARK, strict=True)
def test_only_ended_tasks_are_listed(store: Store) -> None:
    add(store, "open")
    add(store, "in_progress")
    add(store, "done")
    add(store, "cancelled")
    assert store.ended_task_ids() == ("t3", "t4")


@pytest.mark.xfail(reason=MARK, strict=True)
def test_an_empty_store_lists_no_ended_task(store: Store) -> None:
    assert store.ended_task_ids() == ()


@pytest.mark.xfail(reason=MARK, strict=True)
def test_pruning_a_task_removes_its_links_and_keys_and_counts_them(store: Store) -> None:
    task_id = add(store, "done")
    add_rows(store, task_id, keys=2, links=2)
    with store.transaction():
        assert store.prune_task(task_id, at=T0) == Pruned(links=2, keys=2)
    assert store.links(task_id) == []
    assert store.request_key("email", f"{task_id}-k0") is None
    assert store.request_key("email", f"{task_id}-k1") is None


@pytest.mark.xfail(reason=MARK, strict=True)
def test_pruning_one_task_keeps_every_other_tasks_rows(store: Store) -> None:
    kept = add(store, "done")
    gone = add(store, "cancelled")
    add_rows(store, kept)
    add_rows(store, gone)
    with store.transaction():
        assert store.prune_task(gone, at=T0) == Pruned(links=1, keys=1)
    assert [link.task_id for link in store.links(kept)] == [kept]
    assert store.request_key("email", f"{kept}-k0") is not None


@pytest.mark.xfail(reason=MARK, strict=True)
def test_the_task_row_itself_survives_the_prune_unchanged(store: Store) -> None:
    task_id = add(store, "done")
    add_rows(store, task_id)
    before = store.task(task_id)
    with store.transaction():
        store.prune_task(task_id, at=T0)
    assert store.task(task_id) == before
    assert store.ended_task_ids() == (task_id,)


@pytest.mark.xfail(reason=MARK, strict=True)
def test_nothing_to_prune_counts_zero(store: Store) -> None:
    task_id = add(store, "done")
    with store.transaction():
        assert store.prune_task(task_id, at=T0) == Pruned(links=0, keys=0)


@pytest.mark.xfail(reason=MARK, strict=True)
def test_pruning_outside_a_transaction_is_refused(store: Store) -> None:
    task_id = add(store, "done")
    add_rows(store, task_id)
    with pytest.raises(StoreError) as raised:
        store.prune_task(task_id, at=T0)
    assert str(raised.value) == TRANSACTION_MESSAGE
    assert len(store.links(task_id)) == 1


@pytest.mark.xfail(reason=MARK, strict=True)
def test_pruning_at_a_time_that_is_not_utc_is_refused(store: Store) -> None:
    task_id = add(store, "done")
    add_rows(store, task_id)
    with pytest.raises(StoreError) as raised:
        with store.transaction():
            store.prune_task(task_id, at=T0.replace(tzinfo=None))
    assert str(raised.value) == INSTANT_MESSAGE
    assert len(store.links(task_id)) == 1


@pytest.mark.xfail(reason=MARK, strict=True)
def test_pruning_an_unknown_task_is_refused(store: Store) -> None:
    with store.transaction():
        with pytest.raises(StoreError) as raised:
            store.prune_task("t7", at=T0)
    assert str(raised.value) == UNKNOWN_TASK_MESSAGE


@pytest.mark.xfail(reason=MARK, strict=True)
def test_a_run_is_recorded_and_read_back(store: Store) -> None:
    assert store.prune_run(DAY) is None
    with store.transaction():
        store.record_prune(DAY, at=T0, links=3, keys=2)
    assert store.prune_run(DAY) == PruneRun(day=DAY, at=T0, links=3, keys=2)
    assert store.prune_run(date(2026, 12, 21)) is None


@pytest.mark.xfail(reason=MARK, strict=True)
def test_a_second_run_on_the_same_day_adds_its_counts_and_moves_the_instant(
    store: Store,
) -> None:
    later = datetime(2026, 12, 22, 18, tzinfo=UTC)
    with store.transaction():
        store.record_prune(DAY, at=T0, links=3, keys=2)
    with store.transaction():
        store.record_prune(DAY, at=later, links=1, keys=4)
    assert store.prune_run(DAY) == PruneRun(day=DAY, at=later, links=4, keys=6)
    assert store._connection.execute("SELECT count(*) FROM prune_runs").fetchone()[0] == 1


@pytest.mark.xfail(reason=MARK, strict=True)
@pytest.mark.parametrize(("links", "keys"), [(-1, 0), (0, -1)], ids=["links", "keys"])
def test_a_negative_count_is_refused(store: Store, links: int, keys: int) -> None:
    with store.transaction():
        with pytest.raises(StoreError) as raised:
            store.record_prune(DAY, at=T0, links=links, keys=keys)
    assert str(raised.value) == PRUNE_RUN_MESSAGE
    assert store.prune_run(DAY) is None


@pytest.mark.xfail(reason=MARK, strict=True)
def test_recording_a_run_outside_a_transaction_is_refused(store: Store) -> None:
    with pytest.raises(StoreError) as raised:
        store.record_prune(DAY, at=T0, links=0, keys=0)
    assert str(raised.value) == TRANSACTION_MESSAGE


@pytest.mark.xfail(reason=MARK, strict=True)
def test_a_bad_stored_prune_time_is_refused(store: Store) -> None:
    store._connection.execute(
        "INSERT INTO prune_runs (day, at, links, keys) VALUES (?, ?, ?, ?)",
        ("2026-12-22", "synthetic-invalid", 0, 0),
    )
    with pytest.raises(StoreError) as raised:
        store.prune_run(DAY)
    assert str(raised.value) == "invalid stored prune time: 2026-12-22"
    assert raised.value.__cause__ is None
