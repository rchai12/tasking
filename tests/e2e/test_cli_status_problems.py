"""Phase 5h: `docket status` names the open problems under one heading, and still exits 0."""

from datetime import datetime, timedelta

import pytest

from docket import core
from docket.config import get_settings
from docket.store import open_store
from tests.notifier_cases import NOW, at, due_in
from tests.support import fixed_times, run

MARK = "Phase 5h given test: remove this marker"
MARK_4B = "Phase 4b given test: remove this marker"
COLUMNS = "number, pass_at, sent, digest, reminders_failures, digest_failures, skipped"
PASS_AT = "2026-11-20T16:00:00.000000+00:00"
RUNNING = "2026-11-20T16:00:30+00:00"
STALE = "2026-11-20T16:05:01+00:00"
FIRST_RUNNING = "Reminder loop: running, last pass Fri Nov 20 11:00 EST"
FIRST_STALE = "Reminder loop: not running, last pass Fri Nov 20 11:00 EST"


@pytest.fixture(autouse=True)
def home(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DOCKET_TIME_ZONE", "America/New_York")


def ago(minutes: float) -> datetime:
    return NOW - timedelta(minutes=minutes)


def plant(row: tuple) -> None:
    with open_store(get_settings()) as store:
        store._connection.execute(
            f"INSERT INTO loop_status ({COLUMNS}) VALUES (?, ?, ?, ?, ?, ?, ?)", row
        )


def row(
    sent: int = 0,
    digest: int = 0,
    reminders_failures: int = 0,
    digest_failures: int = 0,
    skipped: str = "[]",
) -> tuple:
    return (1, PASS_AT, sent, digest, reminders_failures, digest_failures, skipped)


def plant_waiting_post(minutes: float) -> None:
    """One task whose notice was queued `minutes` ago and never sent."""
    with open_store(get_settings()) as store:
        task = core.create_task(
            store,
            title="Synthetic queued notice",
            source="owner",
            deadline=due_in(2 * 24 * 60),
        )
        pending = [
            reminder
            for reminder in store.reminders(task.id)
            if reminder.claimed_at is None and reminder.voided_at is None
        ][0]
        with store.transaction():
            store.queue_post(
                task.id,
                (pending.id,),
                key="k1",
                kind=pending.kind,
                missed=0,
                at=ago(minutes),
            )


def printed(*lines: str) -> str:
    return "".join(f"{line}\n" for line in lines)


@pytest.mark.xfail(reason=MARK_4B, strict=True)
def test_a_healthy_loop_prints_no_problems(monkeypatch: pytest.MonkeyPatch) -> None:
    plant(row())
    fixed_times(monkeypatch, RUNNING)
    result = run("status")
    assert (result.exit_code, result.stdout, result.stderr) == (
        0,
        printed(FIRST_RUNNING, "Reminders: ok, 0 queued", "Digest: ok"),
        "",
    )


@pytest.mark.xfail(reason=MARK_4B, strict=True)
def test_a_stale_pass_is_reported_as_a_problem(monkeypatch: pytest.MonkeyPatch) -> None:
    plant(row())
    fixed_times(monkeypatch, STALE)
    result = run("status")
    assert (result.exit_code, result.stdout, result.stderr) == (
        0,
        printed(
            FIRST_STALE,
            "Reminders: ok, 0 queued",
            "Digest: ok",
            "Problems:",
            "- The reminder loop is not running.",
        ),
        "",
    )


@pytest.mark.parametrize(
    ("planted", "lines"),
    [
        (
            {"reminders_failures": 29},
            (FIRST_RUNNING, "Reminders: failing for 29 passes, 0 queued", "Digest: ok"),
        ),
        (
            {"reminders_failures": 30},
            (
                FIRST_RUNNING,
                "Reminders: failing for 30 passes, 0 queued",
                "Digest: ok",
                "Problems:",
                "- Reminders have failed for 30 passes.",
            ),
        ),
        (
            {"digest_failures": 29},
            (FIRST_RUNNING, "Reminders: ok, 0 queued", "Digest: failing for 29 passes"),
        ),
        (
            {"digest_failures": 30},
            (
                FIRST_RUNNING,
                "Reminders: ok, 0 queued",
                "Digest: failing for 30 passes",
                "Problems:",
                "- The digest has failed for 30 passes.",
            ),
        ),
    ],
    ids=["reminders-under", "reminders-at", "digest-under", "digest-at"],
)
@pytest.mark.xfail(reason=MARK_4B, strict=True)
def test_a_failing_half_is_a_problem_only_at_the_threshold(
    monkeypatch: pytest.MonkeyPatch, planted: dict[str, int], lines: tuple[str, ...]
) -> None:
    plant(row(**planted))
    fixed_times(monkeypatch, RUNNING)
    result = run("status")
    assert (result.exit_code, result.stdout, result.stderr) == (0, printed(*lines), "")


@pytest.mark.xfail(reason=MARK_4B, strict=True)
def test_skipped_tasks_are_reported_as_a_problem(monkeypatch: pytest.MonkeyPatch) -> None:
    plant(row(skipped='["t4", "t7"]'))
    fixed_times(monkeypatch, RUNNING)
    result = run("status")
    assert (result.exit_code, result.stdout, result.stderr) == (
        0,
        printed(
            FIRST_RUNNING,
            "Reminders: ok, 0 queued",
            "Digest: ok",
            "Skipped tasks: t4, t7",
            "Problems:",
            "- Tasks skipped on a store error: t4, t7.",
        ),
        "",
    )


@pytest.mark.xfail(reason=MARK_4B, strict=True)
def test_a_send_waiting_too_long_is_reported(monkeypatch: pytest.MonkeyPatch) -> None:
    fixed_times(monkeypatch, at(0), RUNNING)
    plant_waiting_post(30)
    plant(row())
    result = run("status")
    assert (result.exit_code, result.stdout, result.stderr) == (
        0,
        printed(
            FIRST_RUNNING,
            "Reminders: ok, 0 queued",
            "Digest: ok",
            "Problems:",
            "- 1 send waiting since Fri Nov 20 10:30 EST.",
        ),
        "",
    )


@pytest.mark.xfail(reason=MARK_4B, strict=True)
def test_every_problem_is_reported_together(monkeypatch: pytest.MonkeyPatch) -> None:
    fixed_times(monkeypatch, at(0), STALE)
    plant_waiting_post(30)
    plant(row(reminders_failures=30, digest_failures=31, skipped='["t4", "t7"]'))
    result = run("status")
    assert (result.exit_code, result.stdout, result.stderr) == (
        0,
        printed(
            FIRST_STALE,
            "Reminders: failing for 30 passes, 0 queued",
            "Digest: failing for 31 passes",
            "Skipped tasks: t4, t7",
            "Problems:",
            "- The reminder loop is not running.",
            "- Reminders have failed for 30 passes.",
            "- The digest has failed for 31 passes.",
            "- Tasks skipped on a store error: t4, t7.",
            "- 1 send waiting since Fri Nov 20 10:30 EST.",
        ),
        "",
    )
