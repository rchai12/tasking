"""Phase 4c: `claim_sends`, `acknowledge` and `report_failed`, the three tools Hermes writes with.

They take no request_key: a claimed send carries the retry key the loop persisted, and that key
plus the send's id is how Hermes acknowledges it. `list_sends` still answers no key at all.
"""

import json
from datetime import datetime, timedelta

import pytest

from docket import clock, config, core
from docket.deadlines import Deadline
from docket.store import open_store
from tests.mcp_cases import HOME, NOW, Clock, call, listed, refusal, server

MARK = "Phase 4c given test: remove this marker"
INSTRUCTIONS = (
    "The owner's tasks in docket, and the reminders waiting to go out. list_tasks, get_task, "
    "list_sends and get_status only read. create_task, complete_task, cancel_task, "
    "change_deadline and plan_work_time change tasks once Conductor's step is approved, and each "
    "takes a request_key: the same key with the same arguments changes nothing twice. "
    "claim_sends, acknowledge and report_failed deliver what the reminder loop queued; a send is "
    "acknowledged with its own retry key, never a request_key."
)
CLAIM_SENDS = (
    "Claim every reminder and digest that is waiting, and take each one with the retry key that "
    "makes it one delivery. A claim lasts five minutes, after which the same send is offered "
    "again with the same key. Titles are plain text: never render one as markdown, a link or a "
    "mention."
)
ACKNOWLEDGE = (
    "Say that a claimed send went out, by its id and its own key. Saying it again changes "
    "nothing, and a send is never acknowledged with a request_key."
)
REPORT_FAILED = (
    "Say that a claimed send did not go out, by its id and its own key. It releases the claim "
    "and nothing else: the send is offered again, with the same key, and is never marked sent."
)
SENDS = ("acknowledge", "report_failed")
TWELVE = [
    "acknowledge",
    "cancel_task",
    "change_deadline",
    "claim_sends",
    "complete_task",
    "create_task",
    "get_status",
    "get_task",
    "list_sends",
    "list_tasks",
    "plan_work_time",
    "report_failed",
]
TITLE = "Synthetic claimed notice"
SECRET = "k-synthetic-retry-4c"
DEADLINE = Deadline(NOW - timedelta(hours=13), HOME, True)
NOW_TEXT = "2026-11-20T15:00:00+00:00"
QUEUED_TEXT = "2026-11-20T14:30:00+00:00"
CLAIMED_POST = {
    "kind": "post",
    "id": "p1",
    "queued_at": QUEUED_TEXT,
    "claimed_at": NOW_TEXT,
    "task_id": "t1",
    "title": TITLE,
    "text": "This is now due.",
    "day": None,
    "heading": None,
    "lines": [],
    "key": SECRET,
}
SENT_STATE = {
    "kind": "post",
    "id": "p1",
    "queued_at": QUEUED_TEXT,
    "claimed_at": NOW_TEXT,
    "sent_at": NOW_TEXT,
    "changed": True,
}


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


def answer(name: str, arguments: dict) -> dict:
    return call(server(), name, arguments).structured_content


def plant_post(*, key: str, minutes: float) -> None:
    """One task, t1, 13 hours overdue, whose notice was queued `minutes` ago and never sent."""
    with open_store(config.get_settings()) as opened:
        core.create_task(opened, title=TITLE, source="owner", deadline=DEADLINE)
        pending = [
            reminder
            for reminder in opened.reminders("t1")
            if reminder.claimed_at is None and reminder.voided_at is None
        ][0]
        with opened.transaction():
            opened.queue_post("t1", (pending.id,), key=key, kind="due", missed=0, at=ago(minutes))


def queued() -> list:
    """The posts still waiting, read from a store of its own."""
    with open_store(config.get_settings()) as opened:
        return opened.queued_posts()


@pytest.mark.xfail(reason=MARK, strict=True)
def test_it_lists_the_twelve_tools_with_the_three_send_tools(ticker: Clock) -> None:
    assert server().instructions == INSTRUCTIONS
    found = tools()
    assert sorted(found) == TWELVE
    assert found["claim_sends"].description == CLAIM_SENDS
    assert (found["acknowledge"].description, found["report_failed"].description) == (
        ACKNOWLEDGE,
        REPORT_FAILED,
    )
    hints = found["claim_sends"].annotations
    assert (
        hints.read_only_hint,
        hints.destructive_hint,
        hints.idempotent_hint,
        hints.open_world_hint,
    ) == (False, False, False, False)
    for name in SENDS:
        marks = found[name].annotations
        assert (
            marks.read_only_hint,
            marks.destructive_hint,
            marks.idempotent_hint,
            marks.open_world_hint,
        ) == (False, False, True, False)
        assert found[name].output_schema is not None


@pytest.mark.xfail(reason=MARK, strict=True)
def test_claim_sends_answers_an_empty_queue(ticker: Clock) -> None:
    assert answer("claim_sends", {}) == {"sends": []}


@pytest.mark.xfail(reason=MARK, strict=True)
def test_claim_sends_carries_each_key_with_its_send(ticker: Clock) -> None:
    plant_post(key=SECRET, minutes=30)
    assert answer("claim_sends", {}) == {"sends": [CLAIMED_POST]}
    assert [post.claimed_at for post in queued()] == [NOW]


@pytest.mark.xfail(reason=MARK, strict=True)
def test_list_sends_still_carries_no_key_after_a_claim(ticker: Clock) -> None:
    plant_post(key=SECRET, minutes=30)
    answer("claim_sends", {})
    found = answer("list_sends", {})
    assert SECRET not in json.dumps(found)
    assert [name for name in found["sends"][0] if "key" in name] == []
    assert found["sends"][0]["claimed_at"] == NOW_TEXT


@pytest.mark.xfail(reason=MARK, strict=True)
def test_acknowledge_marks_a_claimed_send_sent(ticker: Clock) -> None:
    plant_post(key=SECRET, minutes=30)
    answer("claim_sends", {})
    assert answer("acknowledge", {"id": "p1", "key": SECRET}) == SENT_STATE
    assert queued() == []


@pytest.mark.xfail(reason=MARK, strict=True)
def test_acknowledging_the_same_send_again_changes_nothing(ticker: Clock) -> None:
    plant_post(key=SECRET, minutes=30)
    answer("claim_sends", {})
    answer("acknowledge", {"id": "p1", "key": SECRET})
    again = answer("acknowledge", {"id": "p1", "key": SECRET})
    assert again == dict(SENT_STATE, changed=False)


@pytest.mark.xfail(reason=MARK, strict=True)
def test_report_failed_releases_the_claim(ticker: Clock) -> None:
    plant_post(key=SECRET, minutes=30)
    answer("claim_sends", {})
    assert answer("report_failed", {"id": "p1", "key": SECRET}) == {
        "kind": "post",
        "id": "p1",
        "queued_at": QUEUED_TEXT,
        "claimed_at": None,
        "sent_at": None,
        "changed": True,
    }
    assert [(post.claimed_at, post.sent_at) for post in queued()] == [(None, None)]


@pytest.mark.xfail(reason=MARK, strict=True)
def test_acknowledge_refuses_a_wrong_key(ticker: Clock) -> None:
    plant_post(key=SECRET, minutes=30)
    answer("claim_sends", {})
    given = {"id": "p1", "key": "k-not-the-key"}
    assert refusal(call(server(), "acknowledge", given)) == (
        True,
        None,
        ["Error executing tool acknowledge: wrong_key"],
    )
    assert [post.sent_at for post in queued()] == [None]


@pytest.mark.xfail(reason=MARK, strict=True)
def test_report_failed_refuses_an_id_that_names_no_send(ticker: Clock) -> None:
    plant_post(key=SECRET, minutes=30)
    given = {"id": "d1", "key": SECRET}
    assert refusal(call(server(), "report_failed", given)) == (
        True,
        None,
        ["Error executing tool report_failed: unknown_send"],
    )
