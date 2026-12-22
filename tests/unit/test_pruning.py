"""Phase 5i: the retention rule, the home day and the lines `docket prune` prints."""

from datetime import UTC, date, datetime, timedelta

import pytest

from docket import domain, pruning
from docket.pruning import PruneResult
from docket.views import prune_lines

MARK = "Phase 5i given test: remove this marker"
NOW = datetime(2026, 12, 22, 16, tzinfo=UTC)
NY = "America/New_York"
DAY = date(2026, 12, 22)


@pytest.mark.xfail(reason=MARK, strict=True)
def test_the_retention_period_is_a_year() -> None:
    assert domain.PRUNE_AFTER_DAYS == 365


@pytest.mark.xfail(reason=MARK, strict=True)
def test_the_prune_thread_wakes_every_five_minutes() -> None:
    assert pruning.PRUNE_SECONDS == 300


@pytest.mark.xfail(reason=MARK, strict=True)
def test_the_cutoff_is_a_year_before_now() -> None:
    assert pruning.cutoff(NOW) == datetime(2025, 12, 22, 16, tzinfo=UTC)
    assert NOW - pruning.cutoff(NOW) == timedelta(days=domain.PRUNE_AFTER_DAYS)


@pytest.mark.xfail(reason=MARK, strict=True)
@pytest.mark.parametrize(
    ("moment", "zone", "day"),
    [
        (NOW, "UTC", DAY),
        (NOW, NY, DAY),
        (datetime(2026, 12, 22, 2, tzinfo=UTC), NY, date(2026, 12, 21)),
        (datetime(2026, 12, 22, 23, tzinfo=UTC), NY, DAY),
    ],
    ids=["utc", "home-same-day", "home-day-before", "home-evening"],
)
def test_the_home_day_is_the_day_in_the_home_zone(moment: datetime, zone: str, day: date) -> None:
    assert pruning.home_day(moment, zone) == day


@pytest.mark.xfail(reason=MARK, strict=True)
def test_a_result_names_the_day_the_counts_and_the_skipped_tasks() -> None:
    result = PruneResult(day=DAY, links=3, keys=2, skipped=("t4",))
    assert (result.day, result.links, result.keys, result.skipped) == (DAY, 3, 2, ("t4",))
    assert PruneResult(day=DAY, links=0, keys=0).skipped == ()


@pytest.mark.xfail(reason=MARK, strict=True)
@pytest.mark.parametrize(
    ("links", "keys", "line"),
    [
        (0, 0, "Pruned 0 links and 0 retry keys."),
        (1, 1, "Pruned 1 link and 1 retry key."),
        (3, 2, "Pruned 3 links and 2 retry keys."),
    ],
    ids=["nothing", "one-each", "several"],
)
def test_the_summary_line_counts_what_went(links: int, keys: int, line: str) -> None:
    assert prune_lines(links, keys, ()) == [line]


@pytest.mark.xfail(reason=MARK, strict=True)
def test_skipped_tasks_get_their_own_line() -> None:
    assert prune_lines(1, 0, ("t4", "t7")) == [
        "Pruned 1 link and 0 retry keys.",
        "Skipped tasks: t4, t7",
    ]
