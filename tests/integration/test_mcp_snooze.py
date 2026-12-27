"""Phase 4d: `snooze_task`, the thirteenth tool, through an in-memory MCP client.

It is keyed like the other write tools and takes exactly one of `minutes` and `until`. What it
changes is the task's reminders: `get_task` shows one where the quiet ones were, and the task
itself, deadline and work time included, comes back exactly as it was.
"""

from datetime import UTC, datetime

import pytest

from docket import clock, config, core
from docket.deadlines import Deadline
from docket.store import open_store
from tests.mcp_cases import HOME, Clock, call, listed, refusal, server

MARK = "Phase 4d given test: remove this marker"
INSTRUCTIONS = (
    "The owner's tasks in docket, and the reminders waiting to go out. list_tasks, get_task, "
    "list_sends and get_status only read. create_task, complete_task, cancel_task, "
    "change_deadline and plan_work_time change tasks once Conductor's step is approved, and each "
    "takes a request_key: the same key with the same arguments changes nothing twice. snooze_task "
    "takes one too and only quiets a task's reminders until a time the owner asked for; it moves "
    "no deadline. claim_sends, acknowledge and report_failed deliver what the reminder loop "
    "queued; a send is acknowledged with its own retry key, never a request_key."
)
SNOOZE_TASK = (
    "Quiet a task's reminders until later, when the owner asks for more time. Give minutes, 5 to "
    "1440, or until as {date, time, time_zone} with time null meaning 17:00; exactly one of the "
    "two. Every reminder due before then is replaced by one at that time, and the deadline and "
    "the work time never move. The same request_key with the same arguments returns the first "
    "answer."
)
THIRTEEN = [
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
    "snooze_task",
]
TOMORROW = {"date": "2026-11-21", "time": "09:00", "time_zone": HOME}
YESTERDAY = {"date": "2026-11-19", "time": "09:00", "time_zone": HOME}
SECRET_ZONE = {"date": "2026-11-21", "time": "09:00", "time_zone": "Synthetic/Secret"}
TASK = {
    "id": "t1",
    "title": "Pay rent",
    "state": "open",
    "source": "owner",
    "deadline": {
        "at": "2026-11-20T22:00:00+00:00",
        "date": "2026-11-20",
        "time": None,
        "time_zone": HOME,
    },
    "work": None,
    "created_at": "2026-11-20T15:00:00+00:00",
    "updated_at": "2026-11-20T15:00:00+00:00",
}


@pytest.fixture
def ticker(monkeypatch: pytest.MonkeyPatch) -> Clock:
    """DOCKET_TIME_ZONE is New York and the clock stands at 10:00 there on 2026-11-20."""
    found = Clock()
    monkeypatch.setenv("DOCKET_TIME_ZONE", HOME)
    monkeypatch.setattr(clock, "now", found.now)
    return found


def joined(schema: dict, defs: dict) -> str:
    if "$ref" in schema:
        return joined(defs[schema["$ref"].rsplit("/", 1)[-1]], defs)
    if "anyOf" in schema:
        found = set()
        for member in schema["anyOf"]:
            found.update(joined(member, defs).split("|"))
        return "|".join(sorted(found))
    return schema.get("type", "any")


def shape(schema: dict, defs: dict | None = None) -> tuple[dict, list]:
    defs = schema.get("$defs", {}) if defs is None else defs
    properties = {name: joined(value, defs) for name, value in schema["properties"].items()}
    return properties, sorted(schema.get("required", []))


def tools() -> dict:
    return {tool.name: tool for tool in listed(server())}


def answer(built, name: str, arguments: dict) -> dict:
    result = call(built, name, arguments)
    assert result.is_error is False, [part.text for part in result.content]
    return result.structured_content


def seed() -> None:
    """t1 is the owner's, due Friday 17:00 in New York; t2 is done."""
    friday = Deadline(datetime(2026, 11, 20, 22, 0, tzinfo=UTC), HOME, False)
    with open_store(config.get_settings()) as store:
        core.create_task(store, title="Pay rent", source="owner", deadline=friday)
        core.create_task(store, title="Call the bank", source="owner")
        core.change_state(store, "t2", "done", actor="owner")


@pytest.mark.xfail(reason=MARK, strict=True)
def test_it_lists_the_thirteen_tools_with_snooze_task(ticker: Clock) -> None:
    assert server().instructions == INSTRUCTIONS
    found = tools()
    assert sorted(found) == THIRTEEN
    assert found["snooze_task"].description == SNOOZE_TASK
    hints = found["snooze_task"].annotations
    assert (
        hints.read_only_hint,
        hints.destructive_hint,
        hints.idempotent_hint,
        hints.open_world_hint,
    ) == (False, False, True, False)
    assert found["snooze_task"].output_schema is not None


@pytest.mark.xfail(reason=MARK, strict=True)
def test_the_snooze_schema(ticker: Clock) -> None:
    quiet = tools()["snooze_task"].input_schema
    assert shape(quiet) == (
        {
            "id": "string",
            "request_key": "string",
            "minutes": "integer|null",
            "until": "null|object",
        },
        ["id", "request_key"],
    )
    until = quiet["$defs"]["DeadlineInput"]
    assert shape(until, quiet["$defs"]) == (
        {"date": "string", "time": "null|string", "time_zone": "string"},
        ["date", "time", "time_zone"],
    )
    assert until["additionalProperties"] is False


@pytest.mark.xfail(reason=MARK, strict=True)
def test_snooze_task_answers_the_task_and_a_retry_changes_nothing(ticker: Clock) -> None:
    seed()
    built = server()
    arguments = {"id": "t1", "minutes": 1440, "request_key": "run-4d:step-1"}
    quieted = {**TASK, "changed": True}
    assert answer(built, "snooze_task", arguments) == quieted
    assert answer(built, "snooze_task", arguments) == quieted | {"changed": False}


@pytest.mark.xfail(reason=MARK, strict=True)
def test_snooze_task_accepts_an_instant_in_the_deadline_shape(ticker: Clock) -> None:
    seed()
    built = server()
    arguments = {"id": "t1", "until": TOMORROW, "request_key": "run-4d:step-2"}
    assert answer(built, "snooze_task", arguments) == {**TASK, "changed": True}
    detail = answer(built, "get_task", {"id": "t1"})
    assert [row["fire_at"] for row in detail["reminders"]] == ["2026-11-21T14:00:00+00:00"]


@pytest.mark.xfail(reason=MARK, strict=True)
def test_get_task_shows_the_one_reminder_the_snooze_planned(ticker: Clock) -> None:
    seed()
    built = server()
    answer(built, "snooze_task", {"id": "t1", "minutes": 1440, "request_key": "run-4d:step-3"})
    detail = answer(built, "get_task", {"id": "t1"})
    assert detail["reminders"] == [
        {"kind": "late", "fire_at": "2026-11-21T15:00:00+00:00", "sent_at": None},
    ]
    assert detail["deadline"] == TASK["deadline"]


@pytest.mark.parametrize(
    ("arguments", "code"),
    [
        ({"id": "t1", "minutes": 60, "until": TOMORROW, "request_key": "k"}, "invalid_snooze"),
        ({"id": "t1", "request_key": "k"}, "invalid_snooze"),
        ({"id": "t1", "minutes": 4, "request_key": "k"}, "invalid_snooze"),
        ({"id": "t1", "minutes": 1441, "request_key": "k"}, "invalid_snooze"),
        ({"id": "t1", "until": YESTERDAY, "request_key": "k"}, "invalid_snooze"),
        ({"id": "t1", "until": SECRET_ZONE, "request_key": "k"}, "invalid_snooze"),
        ({"id": "t2", "minutes": 60, "request_key": "k"}, "task_ended"),
        ({"id": "t99", "minutes": 60, "request_key": "k"}, "unknown_task"),
        ({"id": "t1", "minutes": 120, "request_key": "used"}, "key_reused"),
        ({"id": "t1", "minutes": 60, "request_key": ""}, "invalid_key"),
    ],
    ids=[
        "both",
        "neither",
        "too-short",
        "too-far",
        "already-past",
        "unknown-zone",
        "ended",
        "beyond-every-id",
        "other-delay",
        "empty-key",
    ],
)
@pytest.mark.xfail(reason=MARK, strict=True)
def test_refusals_are_constant_codes(ticker: Clock, arguments: dict, code: str) -> None:
    seed()
    built = server()
    answer(built, "snooze_task", {"id": "t1", "minutes": 60, "request_key": "used"})
    text = f"Error executing tool snooze_task: {code}"
    assert refusal(call(built, "snooze_task", arguments)) == (True, None, [text])
