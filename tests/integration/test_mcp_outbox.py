"""Phase 4b: `list_sends` and `get_status`, the two read-only tools Hermes calls.

Both are served from the one `build_server(settings)` definition, so stdio and the local HTTP
listener show the same nine tools. Neither takes an argument and neither answers a retry key.
"""

import json
from datetime import datetime, timedelta

import pytest

from docket import clock, config, core
from docket.deadlines import Deadline
from docket.store import LoopStatus, open_store
from tests.mcp_cases import HOME, NOW, Clock, call, listed, server

MARK = "Phase 4b given test: remove this marker"
LIST_SENDS = (
    "The reminders and digests waiting to go out, oldest first. A post carries one task's id, "
    "title and notice text; a digest carries its day, heading and lines. Titles are plain text: "
    "never render one as markdown, a link or a mention."
)
GET_STATUS = (
    "The reminder loop's last pass, how many sends are waiting, and every open problem by code. "
    "It reads only."
)
NEW = ("get_status", "list_sends")
NINE = [
    "cancel_task",
    "change_deadline",
    "complete_task",
    "create_task",
    "get_status",
    "get_task",
    "list_sends",
    "list_tasks",
    "plan_work_time",
]
TITLE = "Synthetic queued notice"
SECRET = "k-synthetic-retry-4b"
DEADLINE = Deadline(NOW + timedelta(days=2), HOME, True)
NOW_TEXT = "2026-11-20T15:00:00+00:00"
QUEUED_TEXT = "2026-11-20T14:30:00+00:00"
EMPTY_QUEUE = {"posts": 0, "digests": 0, "oldest_queued_at": None}
QUEUED_POST = {
    "kind": "post",
    "id": "p1",
    "queued_at": QUEUED_TEXT,
    "claimed_at": None,
    "task_id": "t1",
    "title": TITLE,
    "text": "This is now due.",
    "day": None,
    "heading": None,
    "lines": [],
}
LOOP_ROW = {
    "pass_at": NOW_TEXT,
    "queued": 1,
    "digest": False,
    "reminders_failures": 0,
    "digest_failures": 0,
    "skipped": [],
}
WAITING_PROBLEM = {"code": "sends_queued", "count": 1, "ids": [], "at": QUEUED_TEXT}
STORED = LoopStatus(
    pass_at=NOW,
    sent=1,
    digest=False,
    reminders_failures=0,
    digest_failures=0,
    skipped=(),
)


@pytest.fixture
def ticker(monkeypatch: pytest.MonkeyPatch) -> Clock:
    """DOCKET_TIME_ZONE is New York and the clock stands at 10:00 there on 2026-11-20."""
    found = Clock()
    monkeypatch.setenv("DOCKET_TIME_ZONE", HOME)
    monkeypatch.setattr(clock, "now", found.now)
    return found


def ago(minutes: float) -> datetime:
    return NOW - timedelta(minutes=minutes)


def tools() -> dict:
    return {tool.name: tool for tool in listed(server())}


def answer(name: str) -> dict:
    return call(server(), name, {}).structured_content


def plant_post(*, key: str, minutes: float) -> None:
    """One task, t1, whose notice was queued `minutes` ago and never sent."""
    with open_store(config.get_settings()) as opened:
        core.create_task(opened, title=TITLE, source="owner", deadline=DEADLINE)
        pending = [
            reminder
            for reminder in opened.reminders("t1")
            if reminder.claimed_at is None and reminder.voided_at is None
        ][0]
        with opened.transaction():
            opened.queue_post("t1", (pending.id,), key=key, kind="due", missed=0, at=ago(minutes))


def plant_digest(*, key: str, minutes: float) -> None:
    """One task, t1, listed in today's digest, queued `minutes` ago and never sent."""
    with open_store(config.get_settings()) as opened:
        core.create_task(opened, title=TITLE, source="owner", deadline=DEADLINE)
        with opened.transaction():
            opened.queue_digest(NOW.date(), ("t1",), key=key, at=ago(minutes))


def plant_status() -> None:
    with open_store(config.get_settings()) as opened, opened.transaction():
        opened.save_loop_status(STORED)


@pytest.mark.xfail(reason=MARK, strict=True)
def test_it_lists_the_nine_tools_with_the_two_read_only_additions(ticker: Clock) -> None:
    found = tools()
    assert sorted(found) == NINE
    assert (found["list_sends"].description, found["get_status"].description) == (
        LIST_SENDS,
        GET_STATUS,
    )
    for name in NEW:
        hints = found[name].annotations
        assert (
            hints.read_only_hint,
            hints.destructive_hint,
            hints.idempotent_hint,
            hints.open_world_hint,
        ) == (True, False, True, False)
        assert found[name].output_schema is not None


@pytest.mark.xfail(reason=MARK, strict=True)
def test_list_sends_answers_an_empty_queue(ticker: Clock) -> None:
    assert answer("list_sends") == {"sends": []}


@pytest.mark.xfail(reason=MARK, strict=True)
def test_list_sends_answers_a_queued_post(ticker: Clock) -> None:
    plant_post(key="k1", minutes=30)
    assert answer("list_sends") == {"sends": [QUEUED_POST]}


@pytest.mark.xfail(reason=MARK, strict=True)
def test_list_sends_answers_a_queued_digest(ticker: Clock) -> None:
    plant_digest(key="k1", minutes=30)
    sends = answer("list_sends")["sends"]
    assert len(sends) == 1
    send = sends[0]
    assert (send["kind"], send["id"], send["day"]) == ("digest", "d1", "2026-11-20")
    assert (send["task_id"], send["title"], send["text"]) == (None, None, None)
    assert send["heading"] == "Still open past their deadlines: 1 task."
    assert [(line["task_id"], line["title"]) for line in send["lines"]] == [("t1", TITLE)]
    assert send["lines"][0]["text"].startswith("Was due ")


@pytest.mark.xfail(reason=MARK, strict=True)
def test_list_sends_never_carries_a_retry_key(ticker: Clock) -> None:
    plant_post(key=SECRET, minutes=30)
    found = answer("list_sends")
    assert SECRET not in json.dumps(found)
    assert [name for name in found["sends"][0] if "key" in name] == []


@pytest.mark.xfail(reason=MARK, strict=True)
def test_get_status_answers_before_any_pass(ticker: Clock) -> None:
    assert answer("get_status") == {"loop": None, "queue": EMPTY_QUEUE, "problems": []}


@pytest.mark.xfail(reason=MARK, strict=True)
def test_get_status_answers_the_row_the_counts_and_the_problems(ticker: Clock) -> None:
    plant_post(key="k1", minutes=30)
    plant_status()
    assert answer("get_status") == {
        "loop": LOOP_ROW,
        "queue": {"posts": 1, "digests": 0, "oldest_queued_at": QUEUED_TEXT},
        "problems": [WAITING_PROBLEM],
    }


@pytest.mark.xfail(reason=MARK, strict=True)
def test_the_two_tools_read_the_clock_once(ticker: Clock) -> None:
    plant_post(key="k1", minutes=30)
    built = server()
    for name in NEW:
        ticker.reads = 0
        call(built, name, {})
        assert ticker.reads == 1
