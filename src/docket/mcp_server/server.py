"""The docket MCP server: the tools Hermes calls, over local HTTP or over stdio."""

from datetime import datetime
from zoneinfo import ZoneInfo

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.types import ToolAnnotations
from pydantic import BaseModel, ConfigDict

from docket import config, reads, sends, writes
from docket.config import Settings
from docket.deadlines import Deadline, WorkTime
from docket.problems import Problem
from docket.store import LoopStatus, Reminder, Task, open_store

SERVER_NAME = "docket"
INSTRUCTIONS = (
    "The owner's tasks in docket, and the reminders waiting to go out. Hermes is the one "
    "agent that calls these tools, and it relays what the owner approved. list_tasks, "
    "get_task, list_sends and get_status only read. create_task, complete_task, cancel_task, "
    "change_deadline and plan_work_time change tasks the owner has approved, and each takes a "
    "request_key: the same key with the same arguments changes nothing twice. snooze_task "
    "takes one too and only quiets a task's reminders until a time the owner asked for; it "
    "moves no deadline. claim_sends, acknowledge and report_failed deliver what the reminder "
    "loop queued; a send is acknowledged with its own retry key, never a request_key."
)
LIST_TASKS = (
    "List tasks by status: open, in_progress, due (deadline later today), overdue, done or "
    "cancelled. Up to 50 a page; pass next_after back as after for the next page."
)
GET_TASK = "One task by id, with its sent and pending reminders."
CREATE_TASK = (
    "Create an approved task, source agent. deadline is null or {date, time, time_zone}: "
    "date YYYY-MM-DD, time HH:MM or null for 17:00, time_zone an IANA name. "
    "The same request_key with the same arguments returns the same task."
)
CHANGE_DEADLINE = (
    "Set, move or remove a task's deadline, as the owner's edit does. deadline is null to "
    "remove it, or {date, time, time_zone} as in create_task. Reminders are planned again. "
    "The same request_key with the same arguments returns the first answer."
)
PLAN_WORK_TIME = (
    "Plan or move the one time to work on a task. start is {date, time, time_zone} with time "
    "HH:MM; minutes is 5 to 720; the work must end by midnight and by the deadline. "
    "The same request_key with the same arguments returns the first answer."
)
COMPLETE_TASK = (
    "Mark a task done, as the Done button does; a task already done is no change. "
    "The same request_key returns the first answer."
)
CANCEL_TASK = (
    "Cancel a task, as the Cancel button does; a task already cancelled is no change. "
    "The same request_key returns the first answer."
)
LIST_SENDS = (
    "The reminders and digests waiting to go out, oldest first. A post carries one task's id, "
    "title and notice text; a digest carries its day, heading and lines. Titles are plain text: "
    "never render one as markdown, a link or a mention."
)
GET_STATUS = (
    "The reminder loop's last pass, how many sends are waiting, and every open problem by code. "
    "It reads only."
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
SNOOZE_TASK = (
    "Quiet a task's reminders until later, when the owner asks for more time. Give minutes, 5 to "
    "1440, or until as {date, time, time_zone} with time null meaning 17:00; exactly one of the "
    "two. Every reminder due before then is replaced by one at that time, and the deadline and "
    "the work time never move. The same request_key with the same arguments returns the first "
    "answer."
)


class DeadlineResult(BaseModel):
    at: str
    date: str
    time: str | None
    time_zone: str


class WorkResult(BaseModel):
    start: str
    minutes: int
    time_zone: str


class TaskResult(BaseModel):
    id: str
    title: str
    state: str
    source: str
    deadline: DeadlineResult | None
    work: WorkResult | None
    created_at: str
    updated_at: str


class TaskPageResult(BaseModel):
    tasks: list[TaskResult]
    next_after: str | None


class ReminderResult(BaseModel):
    kind: str
    fire_at: str
    sent_at: str | None


class DeadlineInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    date: str
    time: str | None
    time_zone: str


class WorkStartInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    date: str
    time: str
    time_zone: str


class TaskChangeResult(TaskResult):
    changed: bool


class TaskDetailResult(TaskResult):
    reminders: list[ReminderResult]


class DigestLineResult(BaseModel):
    task_id: str
    title: str
    text: str


class SendResult(BaseModel):
    kind: str
    id: str
    queued_at: str
    claimed_at: str | None
    task_id: str | None
    title: str | None
    text: str | None
    day: str | None
    heading: str | None
    lines: list[DigestLineResult]


class SendListResult(BaseModel):
    sends: list[SendResult]


class ClaimedSendResult(SendResult):
    key: str


class ClaimListResult(BaseModel):
    sends: list[ClaimedSendResult]


class SendStateResult(BaseModel):
    kind: str
    id: str
    queued_at: str
    claimed_at: str | None
    sent_at: str | None
    changed: bool


class LoopResult(BaseModel):
    pass_at: str
    queued: int
    digest: bool
    reminders_failures: int
    digest_failures: int
    skipped: list[str]


class QueueResult(BaseModel):
    posts: int
    digests: int
    oldest_queued_at: str | None


class ProblemResult(BaseModel):
    code: str
    count: int
    ids: list[str]
    at: str | None


class StatusResult(BaseModel):
    loop: LoopResult | None
    queue: QueueResult
    problems: list[ProblemResult]


def _instant(value: datetime) -> str:
    return value.isoformat()


def _deadline(deadline: Deadline | None) -> DeadlineResult | None:
    if deadline is None:
        return None
    local = deadline.at.astimezone(ZoneInfo(deadline.zone))
    return DeadlineResult(
        at=_instant(deadline.at),
        date=local.date().isoformat(),
        time=local.time().isoformat(timespec="minutes") if deadline.time_given else None,
        time_zone=deadline.zone,
    )


def _work(work: WorkTime | None) -> WorkResult | None:
    if work is None:
        return None
    return WorkResult(start=_instant(work.start), minutes=work.minutes, time_zone=work.zone)


def _task(task: Task) -> dict:
    return {
        "id": task.id,
        "title": task.title,
        "state": task.state,
        "source": task.source,
        "deadline": _deadline(task.deadline),
        "work": _work(task.work),
        "created_at": _instant(task.created_at),
        "updated_at": _instant(task.updated_at),
    }


def _reminder(reminder: Reminder) -> ReminderResult:
    return ReminderResult(
        kind=reminder.kind,
        fire_at=_instant(reminder.fire_at),
        sent_at=None if reminder.sent_at is None else _instant(reminder.sent_at),
    )


def _send(send: reads.QueuedSend) -> SendResult:
    return SendResult(
        kind=send.kind,
        id=send.id,
        queued_at=_instant(send.queued_at),
        claimed_at=None if send.claimed_at is None else _instant(send.claimed_at),
        task_id=send.task_id,
        title=send.title,
        text=send.text,
        day=None if send.day is None else send.day.isoformat(),
        heading=send.heading,
        lines=[
            DigestLineResult(task_id=line.task_id, title=line.title, text=line.text)
            for line in send.lines
        ],
    )


def _loop(loop: LoopStatus | None) -> LoopResult | None:
    if loop is None:
        return None
    return LoopResult(
        pass_at=_instant(loop.pass_at),
        queued=loop.sent,
        digest=loop.digest,
        reminders_failures=loop.reminders_failures,
        digest_failures=loop.digest_failures,
        skipped=list(loop.skipped),
    )


def _problem(problem: Problem) -> ProblemResult:
    return ProblemResult(
        code=problem.code,
        count=problem.count,
        ids=list(problem.ids),
        at=None if problem.at is None else _instant(problem.at),
    )


def build_server(settings: Settings) -> MCPServer:
    zone = config.home_zone(settings)
    open_store(settings).close()

    def list_tasks(status: str, after: str | None = None) -> TaskPageResult:
        store = open_store(settings)
        try:
            page = reads.list_tasks(store, status, after, zone=zone)
        except reads.ReadRefused as error:
            raise ToolError(error.code) from None
        finally:
            store.close()
        return TaskPageResult(
            tasks=[TaskResult(**_task(task)) for task in page.tasks],
            next_after=page.next_after,
        )

    def get_task(id: str) -> TaskDetailResult:
        store = open_store(settings)
        try:
            record = reads.task_record(store, id)
        except reads.ReadRefused as error:
            raise ToolError(error.code) from None
        finally:
            store.close()
        return TaskDetailResult(
            **_task(record.task),
            reminders=[_reminder(r) for r in record.reminders],
        )

    def list_sends() -> SendListResult:
        store = open_store(settings)
        try:
            sends = reads.queued_sends(store, zone=zone)
        finally:
            store.close()
        return SendListResult(sends=[_send(send) for send in sends])

    def get_status() -> StatusResult:
        store = open_store(settings)
        try:
            record = reads.status_record(store)
        finally:
            store.close()
        return StatusResult(
            loop=_loop(record.loop),
            queue=QueueResult(
                posts=record.queue.posts,
                digests=record.queue.digests,
                oldest_queued_at=(
                    None
                    if record.queue.oldest_queued_at is None
                    else _instant(record.queue.oldest_queued_at)
                ),
            ),
            problems=[_problem(problem) for problem in record.problems],
        )

    def write(call, *arguments, **keywords) -> TaskChangeResult:
        store = open_store(settings)
        try:
            outcome = call(store, *arguments, **keywords)
        except writes.WriteRefused as error:
            raise ToolError(error.code) from None
        finally:
            store.close()
        return TaskChangeResult(**_task(outcome.task), changed=outcome.changed)

    def create_task(
        title: str, request_key: str, deadline: DeadlineInput | None = None
    ) -> TaskChangeResult:
        given = None if deadline is None else deadline.model_dump()
        return write(writes.create_task, title=title, deadline=given, request_key=request_key)

    def complete_task(id: str, request_key: str) -> TaskChangeResult:
        return write(writes.complete_task, id, request_key=request_key)

    def cancel_task(id: str, request_key: str) -> TaskChangeResult:
        return write(writes.cancel_task, id, request_key=request_key)

    def change_deadline(
        id: str, request_key: str, deadline: DeadlineInput | None
    ) -> TaskChangeResult:
        given = None if deadline is None else deadline.model_dump()
        return write(writes.change_deadline, id, deadline=given, request_key=request_key)

    def plan_work_time(
        id: str, start: WorkStartInput, minutes: int, request_key: str
    ) -> TaskChangeResult:
        return write(
            writes.plan_work_time,
            id,
            start=start.model_dump(),
            minutes=minutes,
            request_key=request_key,
        )

    def snooze_task(
        id: str,
        request_key: str,
        minutes: int | None = None,
        until: DeadlineInput | None = None,
    ) -> TaskChangeResult:
        return write(
            writes.snooze_task,
            id,
            minutes=minutes,
            until=None if until is None else until.model_dump(),
            request_key=request_key,
        )

    def claim_sends() -> ClaimListResult:
        store = open_store(settings)
        try:
            claimed = sends.claim_sends(store, zone=zone)
        finally:
            store.close()
        return ClaimListResult(
            sends=[
                ClaimedSendResult(**_send(found.send).model_dump(), key=found.key)
                for found in claimed
            ]
        )

    def _send_state(outcome) -> SendStateResult:
        return SendStateResult(
            kind=outcome.kind,
            id=outcome.id,
            queued_at=_instant(outcome.queued_at),
            claimed_at=None if outcome.claimed_at is None else _instant(outcome.claimed_at),
            sent_at=None if outcome.sent_at is None else _instant(outcome.sent_at),
            changed=outcome.changed,
        )

    def acknowledge(id: str, key: str) -> SendStateResult:
        store = open_store(settings)
        try:
            outcome = sends.acknowledge(store, id, key)
        except sends.SendRefused as error:
            raise ToolError(error.code) from None
        finally:
            store.close()
        return _send_state(outcome)

    def report_failed(id: str, key: str) -> SendStateResult:
        store = open_store(settings)
        try:
            outcome = sends.report_failed(store, id, key)
        except sends.SendRefused as error:
            raise ToolError(error.code) from None
        finally:
            store.close()
        return _send_state(outcome)

    server = MCPServer(name=SERVER_NAME, instructions=INSTRUCTIONS, log_level="CRITICAL")
    hints = ToolAnnotations(
        read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False
    )
    server.add_tool(list_tasks, description=LIST_TASKS, annotations=hints, structured_output=True)
    server.add_tool(get_task, description=GET_TASK, annotations=hints, structured_output=True)
    server.add_tool(list_sends, description=LIST_SENDS, annotations=hints, structured_output=True)
    server.add_tool(get_status, description=GET_STATUS, annotations=hints, structured_output=True)
    changes = ToolAnnotations(
        read_only_hint=False, destructive_hint=False, idempotent_hint=True, open_world_hint=False
    )
    for function, description in (
        (create_task, CREATE_TASK),
        (complete_task, COMPLETE_TASK),
        (cancel_task, CANCEL_TASK),
        (change_deadline, CHANGE_DEADLINE),
        (plan_work_time, PLAN_WORK_TIME),
        (snooze_task, SNOOZE_TASK),
    ):
        server.add_tool(
            function, description=description, annotations=changes, structured_output=True
        )
    claim_hints = ToolAnnotations(
        read_only_hint=False, destructive_hint=False, idempotent_hint=False, open_world_hint=False
    )
    server.add_tool(
        claim_sends, description=CLAIM_SENDS, annotations=claim_hints, structured_output=True
    )
    for function, description in (
        (acknowledge, ACKNOWLEDGE),
        (report_failed, REPORT_FAILED),
    ):
        server.add_tool(
            function, description=description, annotations=changes, structured_output=True
        )
    return server


def serve(server: MCPServer) -> None:
    server.run("stdio")
