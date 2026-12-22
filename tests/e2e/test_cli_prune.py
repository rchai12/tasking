"""Phase 5i: `docket prune` removes what is past its year and prints one summary line."""

import sqlite3
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest

from docket.config import get_settings
from docket.store import PruneRun, Store, open_store
from tests.support import fixed_times, run

MARK = "Phase 5i given test: remove this marker"
NOW = "2026-12-22T16:00:00+00:00"
LATER = "2026-12-22T18:00:00+00:00"
MOMENT = datetime(2026, 12, 22, 16, tzinfo=UTC)
OLD = datetime(2025, 12, 22, 16, tzinfo=UTC) - timedelta(seconds=1)
DAY = date(2026, 12, 22)
GMAIL = {"provider": "gmail", "message_id": "synthetic-id", "link": "https://mail.example/1"}


@pytest.fixture(autouse=True)
def home(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DOCKET_TIME_ZONE", "America/New_York")


def plant(state: str = "done", at: datetime = OLD, *, key: str = "k1") -> str:
    """One task in `state`, last changed at `at`, with one link and one retry key."""
    with open_store(get_settings()) as store:
        with store.transaction():
            task = store.insert_task(
                title="Synthetic ended task",
                state=state,
                deadline=None,
                work=None,
                source="owner",
                provider=None,
                message_id=None,
                link=None,
                at=at,
            )
            link = store.insert_link(task.id, at=at, **GMAIL)
            store.insert_request_key(
                client="email",
                key=key,
                request={},
                task_id=task.id,
                link_id=link.id,
                at=at,
            )
        return task.id


def remaining(tmp_path: Path) -> tuple[int, int]:
    with Store(tmp_path / "data" / "docket.sqlite3") as store:
        links = store._connection.execute("SELECT count(*) FROM links").fetchone()[0]
        keys = store._connection.execute("SELECT count(*) FROM request_keys").fetchone()[0]
    return links, keys


@pytest.mark.xfail(reason=MARK, strict=True)
def test_prune_says_what_went(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    plant()
    fixed_times(monkeypatch, NOW)
    result = run("prune")
    assert (result.exit_code, result.stdout, result.stderr) == (
        0,
        "Pruned 1 link and 1 retry key.\n",
        "",
    )
    assert remaining(tmp_path) == (0, 0)


@pytest.mark.xfail(reason=MARK, strict=True)
def test_prune_on_an_empty_store_removes_nothing(monkeypatch: pytest.MonkeyPatch) -> None:
    fixed_times(monkeypatch, NOW)
    result = run("prune")
    assert (result.exit_code, result.stdout) == (0, "Pruned 0 links and 0 retry keys.\n")


@pytest.mark.xfail(reason=MARK, strict=True)
def test_prune_keeps_the_rows_of_a_task_ended_within_the_year(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    plant(at=datetime(2026, 6, 1, 12, tzinfo=UTC))
    fixed_times(monkeypatch, NOW)
    result = run("prune")
    assert (result.exit_code, result.stdout) == (0, "Pruned 0 links and 0 retry keys.\n")
    assert remaining(tmp_path) == (1, 1)


@pytest.mark.xfail(reason=MARK, strict=True)
def test_prune_records_the_run_on_the_home_day(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    plant()
    fixed_times(monkeypatch, NOW)
    assert run("prune").exit_code == 0
    with Store(tmp_path / "data" / "docket.sqlite3") as store:
        assert store.prune_run(DAY) == PruneRun(day=DAY, at=MOMENT, links=1, keys=1)


@pytest.mark.xfail(reason=MARK, strict=True)
def test_prune_by_hand_runs_again_on_a_day_already_pruned(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    plant(key="k1")
    fixed_times(monkeypatch, NOW, LATER)
    assert run("prune").stdout == "Pruned 1 link and 1 retry key.\n"
    plant(key="k2")
    assert run("prune").stdout == "Pruned 1 link and 1 retry key.\n"
    assert remaining(tmp_path) == (0, 0)
    with Store(tmp_path / "data" / "docket.sqlite3") as store:
        assert store.prune_run(DAY) == PruneRun(
            day=DAY, at=datetime(2026, 12, 22, 18, tzinfo=UTC), links=2, keys=2
        )


@pytest.mark.xfail(reason=MARK, strict=True)
def test_prune_names_a_task_it_had_to_skip_and_prunes_the_rest(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    first = plant(key="k1")
    bad = plant(key="k2")
    with Store(tmp_path / "data" / "docket.sqlite3") as store:
        store._connection.execute(
            "UPDATE tasks SET updated_at = 'synthetic-invalid' WHERE number = ?",
            (int(bad[1:]),),
        )
    fixed_times(monkeypatch, NOW)
    result = run("prune")
    assert (result.exit_code, result.stdout, result.stderr) == (
        0,
        f"Pruned 1 link and 1 retry key.\nSkipped tasks: {bad}\n",
        "",
    )
    assert remaining(tmp_path) == (1, 1)
    assert first != bad


@pytest.mark.xfail(reason=MARK, strict=True)
def test_prune_refuses_a_newer_store(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    (tmp_path / "data").mkdir(mode=0o700)
    connection = sqlite3.connect(tmp_path / "data" / "docket.sqlite3")
    connection.execute("PRAGMA user_version = 99")
    connection.close()
    fixed_times(monkeypatch, NOW)
    result = run("prune")
    assert (result.exit_code, result.stdout, result.stderr) == (
        1,
        "",
        "unsupported schema version: 99\n",
    )


@pytest.mark.xfail(reason=MARK, strict=True)
def test_prune_without_a_home_zone_refuses_before_the_store(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.delenv("DOCKET_TIME_ZONE")
    result = run("prune")
    assert (result.exit_code, result.stdout, result.stderr) == (
        1,
        "",
        "DOCKET_TIME_ZONE is not set\n",
    )
    assert not (tmp_path / "data").exists()
