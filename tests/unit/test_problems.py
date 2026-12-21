"""Phase 5h: the problems `docket status` reports, and the line each one gets."""

from datetime import UTC, datetime, timedelta

import pytest

from docket import domain, problems
from docket.problems import Problem
from docket.store import LoopStatus, QueuedSends
from docket.views import problem_lines

MARK = "Phase 5h given test: remove this marker"

NOW = datetime(2026, 11, 20, 16, tzinfo=UTC)
NY = "America/New_York"
NOTHING = QueuedSends(posts=0, digests=0, oldest_queued_at=None)


def ago(minutes: float) -> datetime:
    return NOW - timedelta(minutes=minutes)


def status(**changes: object) -> LoopStatus:
    """A recorded pass with nothing wrong, except for the fields given here."""
    fields: dict[str, object] = {
        "pass_at": NOW,
        "sent": 0,
        "digest": False,
        "reminders_failures": 0,
        "digest_failures": 0,
        "skipped": (),
    }
    fields.update(changes)
    return LoopStatus(**fields)  # type: ignore[arg-type]


def codes(status_row: LoopStatus | None, queue: QueuedSends = NOTHING) -> tuple[str, ...]:
    return tuple(problem.code for problem in problems.find_problems(status_row, queue, NOW))


@pytest.mark.xfail(strict=True, reason=MARK)
def test_a_healthy_loop_has_no_problems() -> None:
    assert problems.find_problems(status(), NOTHING, NOW) == ()


@pytest.mark.xfail(strict=True, reason=MARK)
def test_no_recorded_pass_has_no_loop_problems() -> None:
    assert problems.find_problems(None, NOTHING, NOW) == ()


@pytest.mark.xfail(strict=True, reason=MARK)
@pytest.mark.parametrize(
    ("minutes", "expected"),
    [(5, ()), (6, ("loop_stopped",))],
    ids=["exactly-five", "past-five"],
)
def test_a_stale_pass_means_the_loop_stopped(minutes: float, expected: tuple[str, ...]) -> None:
    assert codes(status(pass_at=ago(minutes))) == expected


@pytest.mark.xfail(strict=True, reason=MARK)
@pytest.mark.parametrize(("minutes", "stale"), [(5, False), (6, True)], ids=["five", "six"])
def test_loop_stale_is_the_one_staleness_rule(minutes: float, stale: bool) -> None:
    assert problems.loop_stale(status(pass_at=ago(minutes)), NOW) is stale


@pytest.mark.xfail(strict=True, reason=MARK)
@pytest.mark.parametrize("failures", [29, 30, 31], ids=["under", "at", "over"])
def test_a_failing_reminders_half_is_a_problem_at_the_threshold(failures: int) -> None:
    found = problems.find_problems(status(reminders_failures=failures), NOTHING, NOW)
    expected = () if failures < domain.FAILING_PASSES_ALERT else (("reminders_failing", failures),)
    assert tuple((problem.code, problem.count) for problem in found) == expected


@pytest.mark.xfail(strict=True, reason=MARK)
@pytest.mark.parametrize("failures", [29, 30, 31], ids=["under", "at", "over"])
def test_a_failing_digest_half_is_a_problem_at_the_threshold(failures: int) -> None:
    found = problems.find_problems(status(digest_failures=failures), NOTHING, NOW)
    expected = () if failures < domain.FAILING_PASSES_ALERT else (("digest_failing", failures),)
    assert tuple((problem.code, problem.count) for problem in found) == expected


@pytest.mark.xfail(strict=True, reason=MARK)
def test_skipped_tasks_are_a_problem_with_their_ids() -> None:
    found = problems.find_problems(status(skipped=("t4", "t7")), NOTHING, NOW)
    assert tuple((problem.code, problem.ids) for problem in found) == (
        ("tasks_skipped", ("t4", "t7")),
    )


@pytest.mark.xfail(strict=True, reason=MARK)
@pytest.mark.parametrize(
    ("minutes", "expected"),
    [(15, ()), (16, ("sends_queued",))],
    ids=["exactly-fifteen", "past-fifteen"],
)
def test_a_send_waiting_too_long_is_a_problem(minutes: float, expected: tuple[str, ...]) -> None:
    queue = QueuedSends(posts=1, digests=0, oldest_queued_at=ago(minutes))
    assert codes(status(), queue) == expected


@pytest.mark.xfail(strict=True, reason=MARK)
def test_the_queued_problem_counts_posts_and_digests_together() -> None:
    queue = QueuedSends(posts=2, digests=1, oldest_queued_at=ago(30))
    (problem,) = problems.find_problems(status(), queue, NOW)
    assert (problem.code, problem.count, problem.at) == ("sends_queued", 3, ago(30))


@pytest.mark.xfail(strict=True, reason=MARK)
def test_an_empty_queue_is_never_a_problem() -> None:
    assert codes(status(), QueuedSends(posts=0, digests=0, oldest_queued_at=None)) == ()


@pytest.mark.xfail(strict=True, reason=MARK)
def test_every_problem_is_reported_in_one_fixed_order() -> None:
    queue = QueuedSends(posts=1, digests=1, oldest_queued_at=ago(60))
    found = codes(
        status(
            pass_at=ago(60),
            reminders_failures=30,
            digest_failures=30,
            skipped=("t4",),
        ),
        queue,
    )
    assert found == problems.PROBLEM_CODES


@pytest.mark.xfail(strict=True, reason=MARK)
def test_no_problems_print_nothing() -> None:
    assert problem_lines((), NY, NOW) == []


@pytest.mark.xfail(strict=True, reason=MARK)
@pytest.mark.parametrize(
    ("problem", "line"),
    [
        (Problem("loop_stopped"), "- The reminder loop is not running."),
        (Problem("reminders_failing", count=30), "- Reminders have failed for 30 passes."),
        (Problem("digest_failing", count=42), "- The digest has failed for 42 passes."),
        (
            Problem("tasks_skipped", ids=("t4", "t7")),
            "- Tasks skipped on a store error: t4, t7.",
        ),
        (
            Problem("sends_queued", count=1, at=NOW),
            "- 1 send waiting since Fri Nov 20 11:00 EST.",
        ),
        (
            Problem("sends_queued", count=3, at=NOW - timedelta(minutes=60)),
            "- 3 sends waiting since Fri Nov 20 10:00 EST.",
        ),
    ],
    ids=["loop", "reminders", "digest", "skipped", "one-send", "many-sends"],
)
def test_each_problem_has_its_own_line(problem: Problem, line: str) -> None:
    assert problem_lines((problem,), NY, NOW) == ["Problems:", line]


@pytest.mark.xfail(strict=True, reason=MARK)
def test_the_block_names_every_problem_under_one_heading() -> None:
    found = problem_lines(
        (Problem("loop_stopped"), Problem("tasks_skipped", ids=("t4", "t7"))), NY, NOW
    )
    assert found == [
        "Problems:",
        "- The reminder loop is not running.",
        "- Tasks skipped on a store error: t4, t7.",
    ]
