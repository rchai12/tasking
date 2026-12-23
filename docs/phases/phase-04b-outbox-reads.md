# Phase 4b: The queue-only loop and the outbox read tools

## Goal

Make the reminder loop run with no notifier, so `docket run` queues posts and digests for Hermes instead of standing still, and give Hermes two read-only MCP tools to see that queue and the service's health: `list_sends` and `get_status`. Nothing in this phase claims, acknowledges or sends anything; the `Notifier` protocol and every sending path stay exactly as they are, and a notifier that is given still sends. Claiming, acknowledging and reporting a failure are **4c**; `snooze_task` is **4d**.

Sections: `core`. The `tooling` section runs in the full check.

Follow `docs/phase-conventions.md`. N is 2229, the tests the previous phase (4a) left passing.

Start: `.venv/bin/python -m pytest --no-cov -q --ignore=tests/integration/test_queued_sends_list.py --ignore=tests/integration/test_queue_only_loop.py --ignore=tests/integration/test_reads_outbox.py --ignore=tests/integration/test_mcp_outbox.py` must show `2200 passed, 29 xfailed`. The four ignored files are this phase's new given test files; they cannot import until `store.queued_posts`, `reads.queued_sends` and the two tools exist. The 29 xfailed are the re-pinned tests of earlier phases listed under "Given files". The architect could not run pytest (no shell): if the split differs, `passed + xfailed` must still be **2229** with 0 failed, and you report the real split in your progress entry as a deviation.

## Facts

- `reminders.send_due(store, notifier) -> int` wraps `_send_due(store, notifier) -> tuple[int, tuple[str, ...]]` (`src/docket/reminders.py:19-60`). Per pending task, in one transaction, it queues a post from the due reminders with `key=ids.new_id()` (`:33-40`), then calls `store.claim_posts` and reads the title (`:41-42`); a `StoreError` skips the task (`:43-45`). It then sorts the claimed posts by number (`:47`), sends each `Notice` (`:52`), releases on `NotifierError` (`:55`) and marks sent otherwise (`:58`).
- `reminders.send_digest(store, notifier, *, zone, at) -> bool` (`:77-122`): one clock read, `digest_slot` (`:63-65`), nothing before the slot (`:80-81`); in one transaction it queues the day's digest when `store.digest(day)` is `None` and some task is `_past_last_late` (`:82-91`), then claims it (`:92-97`). With nothing still overdue it marks the claimed digest sent **without calling the notifier** and returns `False` (`:105-108`) — Phase 5e's emptiness check. Otherwise it sorts, builds the lines and sends (`:109-115`).
- `run_pass` (`:144-157`) catches `Exception` around each half into `PassResult(sent, digest, failed, skipped)` (`:128-133`); `run_loop` (`:186-193`) records each pass through `_record` (`:174-183`) and waits `LOOP_SECONDS = 30` (`:125`) on the caller's `Stop` (`:136-141`). `CLAIM_MINUTES = 5` (`:16`).
- `next_status` (`:160-171`) copies `result.sent` into `LoopStatus.sent` and counts a pass with any skipped task as a failing reminders pass.
- `service.run_service(settings, *, notifier, say)` (`src/docket/service.py:20-76`) starts `docket-prune` (`:47`), says the serving line (`:48`), then the MCP line or `NO_MCP_LINE` (`:49-55`), and then **either** `NO_NOTIFIER_LINE` **or** the `docket-loop` thread (`:56-64`); the `finally` sets the stop and joins every thread it started (`:66-76`). `_loop` opens its own store through `store.open_store` and swallows every `Exception` (`:79-90`).
- `NO_NOTIFIER_LINE = "Reminders are not sent until Discord is connected."` (`service.py:16`) names Discord, which the 2026-12-22 decision removed from this app for good (`docs/decisions.md:255-266`).
- `cli.run` passes `notifier=None` (`src/docket/cli.py:76`), so today the loop never runs. `cli.status` (`:160-170`) reads `store.loop_status()` and `store.queued_sends()`, then prints `views.loop_status_lines` and `views.problem_lines(problems.find_problems(...))`; it holds no text of its own.
- `views.loop_status_lines` prints `f"Reminders: {_health(...)}, {status.sent} sent"` and appends `", sent"` to the digest line when `status.digest` is true (`src/docket/views.py:193-206`). `notice_text(kind, missed)` is the kind's line, prefixed by `f"Missed while docket was offline: {missed} reminders.\n"` when `missed >= 2` (`:175-179`); `digest_heading(count)` is `f"Still open past their deadlines: {count} {noun}."` (`:182-184`).
- **The 15-minute alert already exists.** `problems.find_problems(status, queue, now)` (`src/docket/problems.py:30-48`) raises `Problem("sends_queued", count=queue.posts + queue.digests, at=queue.oldest_queued_at)` once the oldest queued send is older than `domain.QUEUE_STALE_MINUTES = 15`, beside `loop_stopped` (`LOOP_STALE_MINUTES = 5`), `reminders_failing` and `digest_failing` (`FAILING_PASSES_ALERT = 30`) and `tasks_skipped`. This phase adds no problem code and no threshold.
- `Post(id, task_id, key, kind, missed, reminder_ids, queued_at, claimed_at, sent_at)` and `DailyDigest(id, day, key, task_ids, queued_at, claimed_at, sent_at)` (`src/docket/store.py:104-125`); `LoopStatus(pass_at, sent, digest, reminders_failures, digest_failures, skipped)` (`:128-135`); `QueuedSends(posts, digests, oldest_queued_at)` (`:138-142`). Post ids are `p<n>`, digest ids `d<n>`.
- `Store.queued_sends()` (`:828`) counts through `_store_posts.select_unsent` (`src/docket/_store_posts.py:101-110`) and `_store_digests.select_unsent` (`src/docket/_store_digests.py:82-85`), which select `number, queued_at` only. **There is no store read that returns the queued rows themselves.** `select_unsent` for posts is `sent_at IS NULL` plus an `EXISTS` clause requiring one reminder that is not voided, ordered by `queued_at, number`; for digests it is `sent_at IS NULL`, ordered the same way. A claimed-but-unsent send is counted.
- `reads.py` holds the read side for the MCP read tools: `ReadRefused(code)`, `TaskPage`, `TaskRecord`, `list_tasks(store, status, after, *, zone)` and `task_record(store, task_id)` (`src/docket/reads.py:19-77`). `list_tasks` reads `clock.now()` inside itself, through the module (`:39`).
- `mcp_server.server.build_server(settings)` (`src/docket/mcp_server/server.py:154-242`) registers **seven** tools: two reads with `ToolAnnotations(read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False)` (`:224-228`) and five writes with `read_only_hint=False` (`:229-241`), each `structured_output=True` and each answering a pydantic `BaseModel`. A read tool opens a store per call and closes it in `finally` (`:159-165`), and turns `reads.ReadRefused` into `ToolError(error.code)` (`:162-163`).
- `mcp_http.build_mcp_app` serves whatever `build_server(settings)` registers (`src/docket/mcp_http.py:55`), so a tool added here is served over both stdio (Conductor) and local HTTP (Hermes) with no further wiring.
- `tests/integration/test_queued_sends.py` is the model for planting a post or a digest by hand: `make_task` (`:20-24`), `queue_post` (`:27-38`) and `queue_digest` (`:41-44`). `tests/mcp_cases.py` is the model for calling a tool in memory: `server()`, `listed(built)`, `call(built, name, arguments)` and `Clock` (`:23-59`).
- Probes are frozen with their phase and are not rerun (`docs/roadmap.md:81`). `docs/verification/probe-04a.py:26` and `probe-05g.py:25` both hold the old Discord line; they stay exactly as they are.

## Owner's decisions

**2026-12-23, the ten answers, each as recommended:**

1. **The split.** The roadmap's 4b row becomes three phases: **4b** (this one) the queue-only loop plus the read tools `list_sends` and `get_status`; **4c** the keyed write tools (one `claim_sends`, acknowledge by send id plus the send's own retry key, idempotent by state, and report-failed releasing only); **4d** `snooze_task`. The whole row at once was about 375 production lines and 18 requirements, past the architect's limits.
2. **One code path.** `send_due`, `send_digest`, `run_pass` and `run_loop` take `Notifier | None`; `None` means queue and stop, with no claim and no send. The `Notifier` protocol is untouched and every existing notifier test keeps passing.
3. **No migration.** `loop_status.sent` is reused and only the wording in `views` changes.
4. **The emptiness check stays.** In queue-only mode the loop still marks an emptied digest sent, directly, so Hermes is not offered a digest with nothing in it.
5. **No gate.** The loop always runs in `docket run`, with or without a Hermes token.
6. **One `Send` shape** with `kind` `post` or `digest`, the send id, the task id and title for a post, the day and lines for a digest, the text rendered by `views`, and `queued_at`; a typed output schema and `readOnlyHint`. Whether the list carries the retry key is the architect's call.
7. to 9. are 4c's, and are named in "Out of scope".
10. **One `get_status` tool**, structured data only: the `LoopStatus` fields, the `QueuedSends` counts and oldest time, and each `Problem` as its code, count, ids and time. No rendered CLI text.

The owner also asked the architect to settle the new line's text, the new read SQL, the output models, the tool count, what `docket status` prints, and every re-pin.

## Architect's decisions

- **`list_sends` does not carry the retry key.** The key is the single-delivery token: one key, one message, whoever holds it. Handing it out with an *unclaimed* send would let Hermes send without claiming and make the claim-then-acknowledge design decorative, because a 5-minute expiry only protects a send that was claimed in the first place. 4c's `claim_sends` is the one tool that returns a key, and it returns it only for a send it has just claimed. Requirement 8 therefore forbids the field, and searches Q7 and Q8, the given test `test_list_sends_never_carries_a_retry_key` and spot check S8 pin its absence.
- **`claimed_at` is carried**, as an instant or `null`. It costs nothing, it tells Hermes which sends another run already holds, and 4c makes it meaningful. It is not a secret.
- **The new line is `service.NO_NOTIFIER_LINE = "Reminders are queued for Hermes to claim."`** The constant keeps its name (it is still the line said when no notifier is given), so only its value moves and `docs/progress.md`'s record of the name from 5g stays true. The text names no Discord, states what now happens, and keeps `docket run` at three lines, so the shape every service test asserts is unchanged.
- **Both words change in `views`, not one.** `Reminders: ok, N queued` **and** `Digest: ok, queued`. From this phase on the only writer of `loop_status` is `run_loop`, and its only production caller is `docket run`, which passes `notifier=None`; so a stored row never describes a send that went out, and one of the two lines saying `sent` while the other said `queued` would be worse than either. Requirement 10 states the wording with no condition attached: the words are `queued` always. A later phase that gives `docket run` a real outbox notifier revisits them.
- **The new SQL is a new function per table**, `select_queued`, beside the existing `select_unsent`, with the same `WHERE` and the same `ORDER BY queued_at, number` but every column of the row. It is not a widening of `select_unsent`, because `queued_sends()`'s counts and this phase's list must provably agree, and two call sites sharing one predicate written twice in the file's existing style is cheaper to verify than one changed signature with two callers. Repeating the posts `EXISTS` clause matches the file, which already spells it out three times.
- **The reading lives in `reads.py`**, beside the other MCP read logic, and reads `clock.now()` once inside itself, exactly as `list_tasks` does, so the tools read no clock and hold no decision.
- **A digest line is listed when its task is open and still has a deadline**, sorted by deadline then task number, which is the order and the subset a real send would use. A task finished or stripped of its deadline since the digest was queued drops out. This is a read of what the store holds, not a second overdue rule: the loop is what decides what to queue.
- **An emptied digest can be listed for at most one loop interval.** Requirement 2 has the loop mark it sent on its next pass, so the window is 30 seconds and nothing claims or sends it meanwhile. `list_sends` reports it with the lines that still qualify (possibly none) rather than hiding it, because `get_status`'s counts come from `queued_sends()` and the two answers must agree.
- **`LoopResult.queued`, not `sent`.** The tool's field matches the words `docket status` now prints. The stored column keeps its name; the translation happens once, in the tool.
- **`INSTRUCTIONS` is unchanged.** The two descriptions carry what Hermes needs, and changing the server's instructions would re-pin another test for no behaviour.
- **Nine tools after this phase**, over both transports from the one `build_server(settings)`: `cancel_task`, `change_deadline`, `complete_task`, `create_task`, `get_status`, `get_task`, `list_sends`, `list_tasks`, `plan_work_time`.
- **`cli.py` is not in scope.** `docket status` prints exactly what it prints today except the two words, because every line it shows comes from `views`.
- **The 5g guide's S9 row is historical.** It names `test_without_a_notifier_only_the_api_runs`, which requirement 4 makes false and this phase renames. Guides are not rerun; this phase's guide carries the replacement spot check.

## Requirements

1. **Queue-only sending.** `reminders.send_due(store, notifier: Notifier | None) -> int` and `reminders._send_due(store, notifier: Notifier | None) -> tuple[int, tuple[str, ...]]`: when `notifier is None`, each pending task's due reminders are still queued as one post with `key=ids.new_id()` in that task's own transaction, a `StoreError` still skips the task and names it in the skipped tuple, and then nothing else happens — `claim_posts` is not called, no title is read, no `Notice` is built and nothing is sent or released. The returned count is the number of posts **queued by this pass**, so a second pass over the same queue returns `0`. With a notifier the function behaves exactly as before.
2. **Queue-only digests.** `reminders.send_digest(store, notifier: Notifier | None, *, zone: str, at: time) -> bool`: when `notifier is None` and the slot has passed, the day's digest is still queued when there is none and some task is past its last late reminder, and the return is `True` exactly when this pass queued it. The digest is **not** claimed and **not** sent. Phase 5e's emptiness check stays: when the day's digest exists, is unsent and no task of it is still past its last late reminder, `store.mark_digest_sent` is called directly and the return is `False`. Before the slot nothing happens and the return is `False`. With a notifier the function behaves exactly as before.
3. **The pass and the loop.** `reminders.run_pass(store, notifier: Notifier | None, *, zone: str, at: time) -> PassResult` and `reminders.run_loop(store, notifier: Notifier | None, *, zone: str, at: time, stop: Stop) -> int` accept `None` and pass it through unchanged; each half still catches `Exception` alone, `PassResult.sent` carries the queued count and `next_status` still copies it into `LoopStatus.sent`. No new field, no new constant and no migration.
4. **The service.** `service.NO_NOTIFIER_LINE` becomes `"Reminders are queued for Hermes to claim."`, and `run_service` says it **and** starts the `docket-loop` thread, with or without a notifier and with or without a Hermes token: the `if notifier is None:` fork over the thread is gone, the thread's target still receives the given `notifier` (which may be `None`), and the thread is still named `LOOP_THREAD`, still opens its own store in itself through `store.open_store`, still swallows every `Exception`, and is still stopped and joined in the `finally`. The order of the lines is unchanged: the serving line, the MCP line or `NO_MCP_LINE`, then this line. A service that refuses to start still starts no thread.
5. **The store reads.** `_store_posts.select_queued(connection) -> list[sqlite3.Row]` and `_store_digests.select_queued(connection) -> list[sqlite3.Row]` select every column of the row (`number, task, key, kind, missed, queued_at, claimed_at, sent_at` and `number, day, key, queued_at, claimed_at, sent_at`) under exactly the `WHERE` of that table's `select_unsent`, ordered by `queued_at, number`. `Store.queued_posts() -> list[Post]` and `Store.queued_digests() -> list[DailyDigest]` decode them with the same helpers and the same `StoreError` text as `queued_sends()` and the other post and digest reads, and each list has exactly one entry per send that `queued_sends()` counts.
6. **The read.** `reads.py` gains, with no clock read outside itself and no key anywhere:
   - `reads.POST = "post"` and `reads.DIGEST = "digest"`;
   - `@dataclass(frozen=True) class DigestEntry: task_id: str; title: str; text: str`;
   - `@dataclass(frozen=True) class QueuedSend` with `kind: str`, `id: str`, `queued_at: datetime`, `claimed_at: datetime | None`, then `task_id: str | None = None`, `title: str | None = None`, `text: str | None = None`, `day: date | None = None`, `heading: str | None = None`, `lines: tuple[DigestEntry, ...] = ()`;
   - `reads.queued_sends(store: Store, *, zone: str) -> tuple[QueuedSend, ...]`, which reads `clock.now()` once through the module and returns every queued post and digest sorted by `queued_at`, then `kind` (`digest` before `post`), then the send's number. A post carries `kind=POST`, its `id`, `queued_at`, `claimed_at`, its `task_id`, that task's `title` and `text=views.notice_text(post.kind, post.missed)`, and no `day`, `heading` or lines. A digest carries `kind=DIGEST`, its `id`, `queued_at`, `claimed_at`, its `day`, its `lines` and `heading=views.digest_heading(len(lines))`, and no `task_id`, `title` or `text`; a line is made for each of the digest's tasks that is in an open state and still has a deadline, sorted by that deadline then the task's number, with `text="Was due " + views.deadline_text(task.deadline, zone, now)`. A `StoreError` propagates; no `ReadRefused` is raised, because neither tool takes an argument.
7. **The status read.** `reads.py` also gains `@dataclass(frozen=True) class StatusRecord: loop: LoopStatus | None; queue: QueuedSends; problems: tuple[Problem, ...]` and `reads.status_record(store: Store) -> StatusRecord`, which reads `clock.now()` once through the module and returns `store.loop_status()`, `store.queued_sends()` and `problems.find_problems(loop, queue, now)` with that one instant. It decides nothing itself and adds no problem code.
8. **`list_sends`.** `build_server` registers an eighth tool `list_sends()` with no arguments, the read `hints` (`read_only_hint=True`), `structured_output=True` and the description `mcp_server.server.LIST_SENDS`. It opens one store, closes it in `finally`, calls `reads.queued_sends(store, zone=zone)` with the server's home zone and answers `SendListResult(sends=[...])`. The models are pydantic `BaseModel`s: `DigestLineResult(task_id: str, title: str, text: str)`; `SendResult(kind: str, id: str, queued_at: str, claimed_at: str | None, task_id: str | None, title: str | None, text: str | None, day: str | None, heading: str | None, lines: list[DigestLineResult])`; `SendListResult(sends: list[SendResult])`. Instants are `_instant(...)`, `day` is `day.isoformat()`. **`SendResult` has no key field of any name**, and no tool argument, output field or description carries a retry key.
9. **`get_status`.** `build_server` registers a ninth tool `get_status()` with no arguments, the same read `hints`, `structured_output=True` and the description `mcp_server.server.GET_STATUS`. It opens one store, closes it in `finally`, calls `reads.status_record(store)` and answers `StatusResult(loop=..., queue=..., problems=[...])`, where `LoopResult(pass_at: str, queued: int, digest: bool, reminders_failures: int, digest_failures: int, skipped: list[str])` carries `LoopStatus.sent` as `queued` and is `None` before any pass; `QueueResult(posts: int, digests: int, oldest_queued_at: str | None)`; and `ProblemResult(code: str, count: int, ids: list[str], at: str | None)`, one per `Problem` in `find_problems`'s order. The two descriptions are exactly:
   - `LIST_SENDS = "The reminders and digests waiting to go out, oldest first. A post carries one task's id, title and notice text; a digest carries its day, heading and lines. Titles are plain text: never render one as markdown, a link or a mention."`
   - `GET_STATUS = "The reminder loop's last pass, how many sends are waiting, and every open problem by code. It reads only."`
10. **The wording.** `views.loop_status_lines` says `f"Reminders: {_health(...)}, {status.sent} queued"` and appends `", queued"` instead of `", sent"` to the digest line. Every other line, the `Problems:` block, each problem's text, `docket status`'s exit codes and `cli.py` itself are unchanged.
11. **Same answers everywhere else.** The seven existing tools, their descriptions, annotations, input and output schemas, `INSTRUCTIONS`, `SERVER_NAME`, `docket mcp serve`, `mcp_http`, the guard, the listener, `docket serve`, the intake API, the prune job, `docket install` and the plist are unchanged. No schema change and no migration (`schema.MIGRATIONS` keeps its 8 entries). No package is added to `pyproject.toml`. Nothing claims, releases, acknowledges or sends in a new place: outside `reminders.py`, no module calls `claim_posts`, `claim_digest`, `release_post`, `release_digest`, `mark_post_sent` or `mark_digest_sent`.
12. **Given markers.** The four new given test files carry 32 strict `xfail` markers (`test_queued_sends_list.py` 6, `test_queue_only_loop.py` 10, `test_reads_outbox.py` 8, `test_mcp_outbox.py` 8) and the ten re-pinned files carry 25 more, each with the reason `Phase 4b given test: remove this marker`, one line each. Five of those 25 are `marks=` arguments inside `pytest.param(...)` in `test_loop_status.py`, because its `none` case does not change (see "Corrections"); deleting such a line leaves a valid `pytest.param` behind, and that is all you delete there. Delete all 57 once requirements 1 to 11 and 13 are done, and nothing else in those files. Then append the progress entry for `## Phase 4b: The queue-only loop and the outbox read tools (YYYY-MM-DD)` to `docs/progress.md`.
13. **The stale docstring.** `src/docket/notifier.py`'s module docstring still says Stage 4 will implement `Notifier` with "the shared Discord service's client", which the 2026-12-22 decision retired and which makes search Q10 (`Discord|discord` under `src`) match. Replace **exactly** these two lines (`src/docket/notifier.py:3-4`):

    ```
    Stage 4 implements `Notifier` with the shared Discord service's client; until then only the
    tests' fake does. A notice carries a retry key, a task id, the task's plain-text title and fixed
    ```

    with **exactly** these two lines:

    ```
    The app has no outbound path to a chat service: the loop queues posts and digests for Hermes
    to claim over MCP. A notice carries a retry key, a task id, the task's plain-text title and fixed
    ```

    Nothing else in that file changes: no line of code, no import, no name, no annotation. The next line, beginning `text; a digest carries ...`, still flows on from `and fixed`, and `git diff HEAD --numstat -- src/docket/notifier.py` prints `2	2`.

## Given files

Already committed with this spec; never change them, except the markers of requirement 12.

| File | What it is |
|---|---|
| `tests/integration/test_queued_sends_list.py` | New: `Store.queued_posts` and `Store.queued_digests` (6 functions, 6 tests) |
| `tests/integration/test_queue_only_loop.py` | New: `send_due`, `send_digest`, `run_pass` and `run_loop` with no notifier (10 functions, 10 tests) |
| `tests/integration/test_reads_outbox.py` | New: `reads.queued_sends` and `reads.status_record` (9 functions, 9 tests, 8 markers; the ninth, `test_sends_sort_by_time_then_kind_then_number`, was added after the coder's run and carries no marker, see "Corrections" item 6) |
| `tests/integration/test_mcp_outbox.py` | New: the two tools in memory (8 functions, 8 tests) |
| `docs/verification/probe-04b.py` | The verifier's probe |

Re-pinned tests of earlier phases, each with one marker and the new expected value already written in:

| File | Test | Re-pinned because |
|---|---|---|
| `tests/integration/test_service.py` | `test_without_a_notifier_only_the_api_runs`, renamed `test_without_a_notifier_the_loop_queues_beside_the_api` | the loop now runs with no notifier and records a pass (requirement 4) |
| `tests/integration/test_service_prune.py` | `test_the_prune_job_runs_without_a_notifier` | the third line's text |
| `tests/integration/test_service_prune.py` | `test_the_prune_job_opens_its_own_store_in_its_own_thread` | the loop thread now opens a store too, so the assertion cannot be an ordered list |
| `tests/integration/test_service_mcp.py` | `test_without_a_hermes_token_no_listener_runs`, `test_with_a_hermes_token_the_listener_runs_beside_the_api`, `test_the_mcp_app_is_built_on_the_main_thread_before_a_line_is_said` | the file's `WAITING` constant (3 markers, 3 tests) |
| `tests/e2e/test_cli_run_mcp.py` | `test_run_says_where_mcp_is_served`, `test_run_says_mcp_is_not_served_without_a_hermes_token`, `test_run_takes_the_mcp_port_from_the_setting` | the file's `WAITING` constant (3 markers, 3 tests) |
| `tests/e2e/test_cli_run.py` | `test_run_says_where_and_that_reminders_wait`, renamed `test_run_says_where_and_that_reminders_are_queued` | the line's text, and the loop now runs so the row count is no longer provably 0 |
| `tests/integration/test_loop_status.py` | `test_loop_status_lines`, the five ids other than `none` (5 tests, 5 `marks=` lines) | `queued` replaces `sent` in both lines (requirement 10); the `none` case prints neither word and stays an ordinary passing test |
| `tests/e2e/test_cli_status.py` | `test_status_prints_the_stored_row` (2 tests, 1 marker) | the same, through the CLI |
| `tests/e2e/test_cli_status_problems.py` | `test_a_healthy_loop_prints_no_problems`, `test_a_stale_pass_is_reported_as_a_problem`, `test_a_failing_half_is_a_problem_only_at_the_threshold` (4 tests, 1 marker), `test_skipped_tasks_are_reported_as_a_problem`, `test_a_send_waiting_too_long_is_reported`, `test_every_problem_is_reported_together` | the same (6 markers, 9 tests) |
| `tests/integration/test_mcp_http.py` | `test_hermes_lists_the_seven_tools_over_http`, renamed `test_hermes_lists_the_nine_tools_over_http`, and `test_a_call_carries_no_session_because_the_listener_is_stateless` | the file's `TOOLS` constant gains `get_status` and `list_sends` (2 markers, 2 tests) |
| `tests/integration/test_mcp_edits.py` | `test_it_lists_the_two_edit_tools_with_the_write_hints` | the exhaustive tool list gains the two names |

The given tests check that:

- the store lists every unsent post and digest whole, oldest first, keeps a claimed one, drops a sent one and a post whose reminders are all voided, and agrees send for send with `queued_sends()`'s counts;
- with no notifier one pass queues one post per overdue task and claims nothing, a second pass queues nothing more, the day's digest is queued once and never sent, an emptied digest is marked sent without a notifier, nothing happens before the slot, `run_pass` reports what it queued, `run_loop` records it, and a pass **with** a notifier still sends;
- a queued post reads back with its task's title and notice text (the coalesced two-line text included), a digest with its day, heading and lines, a task that ended drops out of a digest's lines, sends come back oldest first, and the status record holds the stored row, the counts and the problems, with no row before the first pass;
- the server lists nine tools, the two new ones carry `readOnlyHint` and an output schema, `list_sends` answers an empty queue and a queue holding one post and one digest, **no answer carries a retry key**, `get_status` answers before and after a pass, and each tool reads the clock once.

Given test count: **33** new (the four files above: 32 behind markers, plus the unmarked ordering test added after the coder's run, "Corrections" item 6). Before you start they cannot be collected; that is why the Start command ignores them.

## Tests to write

None are required: the given tests and the probe cover requirements 1 to 11 and every line and branch they need. If a private helper you add has a branch they miss, cover it in a new `tests/integration/test_reads_outbox_more.py`, never by changing a given test.

## Scope

| Path | Change |
|---|---|
| `src/docket/reminders.py` | edit: requirements 1 to 3 |
| `src/docket/service.py` | edit: requirement 4 |
| `src/docket/_store_posts.py` | edit: requirement 5 (`select_queued`) |
| `src/docket/_store_digests.py` | edit: requirement 5 (`select_queued`) |
| `src/docket/store.py` | edit: requirement 5 (`queued_posts`, `queued_digests`) |
| `src/docket/reads.py` | edit: requirements 6 and 7 |
| `src/docket/mcp_server/server.py` | edit: requirements 8 and 9 |
| `src/docket/views.py` | edit: requirement 10 |
| `src/docket/notifier.py` | edit: requirement 13, the module docstring's two lines and nothing else |
| `tests/integration/test_queued_sends_list.py` | delete the 6 markers only |
| `tests/integration/test_queue_only_loop.py` | delete the 10 markers only |
| `tests/integration/test_reads_outbox.py` | delete the 8 markers only; its ninth test is the architect's and carries none |
| `tests/integration/test_mcp_outbox.py` | delete the 8 markers only |
| `tests/integration/test_service.py`, `tests/integration/test_service_mcp.py`, `tests/integration/test_loop_status.py`, `tests/integration/test_mcp_http.py`, `tests/integration/test_mcp_edits.py`, `tests/e2e/test_cli_run.py`, `tests/e2e/test_cli_run_mcp.py`, `tests/e2e/test_cli_status.py` | delete the markers only (1, 3, 5, 2, 1, 1, 3, 1) |
| `tests/integration/test_service_prune.py` | delete the 2 markers only |
| `tests/e2e/test_cli_status_problems.py` | delete the 6 markers only |
| `tests/integration/test_reads_outbox_more.py` | create, only if you need it |
| `docs/progress.md` | append your entry |

`scripts/critical_modules.txt` needs no change: every module above is already listed.

## Out of scope

- **4c:** `claim_sends` (one call claiming everything claimable and returning each send **with** its retry key), acknowledging by send id plus that key (idempotent by state, refusing a mismatched key), and reporting a failure (which releases the claim only, as `NotifierError` does today). No part of that state machine belongs here.
- **4d:** `snooze_task`. The keyed `approve` tool, proposals and `list_proposals`: Stage 10.
- An outbox-backed `Notifier` implementation, and any change to the `Notifier` protocol, `Notice`, `Digest` or `DigestLine`. In `notifier.py` only requirement 13's two docstring lines change; no code in that file is touched.
- Any migration or schema change, any new column, table, problem code, threshold or setting; `domain.py`, `problems.py`, `schema.py` and `config.py` are untouched.
- Any change to `cli.py`, to `docket status`'s structure, to `problems.find_problems`, to the problem texts, or to `views` beyond the two words of requirement 10.
- Any change to the seven existing tools, `INSTRUCTIONS`, `mcp_http.py`, the guard, the listener, `docket install` or the plist.
- Rate limits, request logging, per-call auditing of MCP reads, paging or filtering for `list_sends`, a `since` argument, and any new dependency.
- Rerunning or editing `docs/verification/probe-04a.py` and `probe-05g.py`: they are frozen with their phases and still hold the old line.
- Any change to a given file beyond the markers, to `AGENTS.md`, to `docs/architecture.md` or to `docs/decisions.md`.

## Rules that bite

- **Nothing without approval.** This phase creates, changes and ends no task. `list_sends` and `get_status` read; the loop queues what the planner already decided.
- **No retry key leaves the app in this phase.** No tool argument, output field, description or error names a key. The guard against it is requirement 8, search Q11 and spot check S8.
- **Claim then acknowledge stays whole.** Nothing outside `reminders.py` calls a claim, release or mark-sent function; the 5-minute expiry, `CLAIM_MINUTES`, is not read, copied or re-expressed here.
- **Titles are untrusted** plain text of at most 100 characters. They are carried as data in `title` and in a digest line, never rendered, never put in a message or an error; `LIST_SENDS` tells Hermes not to render one as markdown, a link or a mention.
- **Error messages are constant text plus identifiers**: the store's existing `invalid stored ...: <id>` texts and the existing refusal codes only. No title, body, key or library text is echoed.
- **Time from one place.** `clock.now()` through the module, once in `reads.queued_sends` and once in `reads.status_record`; the tools read no clock and the two new `reads` functions are the only new callers. `reminders` keeps its one read per pass. No module allocates an id outside the two existing `ids.new_id()` calls in `reminders.py`.
- **Network.** Nothing here opens a socket; the tools answer on the transports 4a built, 127.0.0.1 only. Tests touch no network.
- **No telemetry, no logging, no print** outside `cli.py`.
- **Critical modules**: `reminders.py`, `service.py`, `store.py`, `_store_posts.py`, `_store_digests.py`, `reads.py`, `mcp_server/server.py` and `views.py` are all critical; every line and branch is covered, with no `pragma: no cover`.
- **Phase 5c's import rule**: no `docket` import inside a function in the modules you touch.
- If you stop before finishing, still write the progress entry with a `Stopped:` first follow-up (`docs/phase-conventions.md`, "When you stop").
- Commands start with `.venv/bin/python`; no bare `python3`, `pytest` or `ruff`.

## Acceptance

| Command | Must show |
|---|---|
| the Start command above (before you start) | `2200 passed, 29 xfailed`, or any split whose `passed + xfailed` is 2229 with 0 failed |
| `.venv/bin/python scripts/check.py --first core` | last line `All checks passed.`; summary lists `tests (core): passed`; at least 2262 passed, 0 failed, 0 skipped, 0 xfailed; no warnings summary; every line of the `Sections:` table shows 0 failed |
| `.venv/bin/python -m pytest tests/integration/test_queued_sends_list.py tests/integration/test_queue_only_loop.py tests/integration/test_reads_outbox.py tests/integration/test_mcp_outbox.py --no-cov -q` | `33 passed` |
| `.venv/bin/python -m coverage report --include=src/docket/reminders.py,src/docket/service.py,src/docket/store.py,src/docket/_store_posts.py,src/docket/_store_digests.py,src/docket/reads.py,src/docket/mcp_server/server.py,src/docket/views.py --fail-under=100`, right after `check.py` | exit 0, `TOTAL` at `100%` |
| `.venv/bin/python docs/verification/probe-04b.py` | every line ends in `ok`; last line `FAILURES 0` |
| `grep -c "^## Phase 4b: " docs/progress.md` | `1` |
| `.venv/bin/python scripts/check_reports.py --phase 4b` | `Reports OK.` |
| `.venv/bin/python -m pip list --format=freeze \| wc -l` | the same count as before this phase (`52` when Phase 5g measured it): no package is added. `\|` is a `|` in the command |
| `git diff HEAD --stat -- docs/verification/probe-04b.py docs/verification/probe-04a.py docs/verification/probe-05g.py tests/fakes.py tests/support.py tests/conftest.py tests/sections.toml tests/mcp_cases.py tests/notifier_cases.py tests/integration/test_queued_sends.py docs/reviews AGENTS.md pyproject.toml scripts/check.py scripts/critical_modules.txt src/docket/cli.py src/docket/mcp_http.py src/docket/problems.py src/docket/domain.py src/docket/schema.py src/docket/config.py src/docket/launchd.py src/docket/web.py src/docket/core.py` | no output |
| `git diff HEAD --numstat -- src/docket/notifier.py` | `2	2`: requirement 13's two docstring lines, nothing else |
| `git diff HEAD --numstat -- tests/integration/test_queued_sends_list.py tests/integration/test_queue_only_loop.py tests/integration/test_reads_outbox.py tests/integration/test_mcp_outbox.py` | `0	6`, `0	10`, `17	8` and `0	8` for those files, in that order; the 17 added lines in `test_reads_outbox.py` are the architect's ordering test ("Corrections" item 6), not yours |
| `git diff HEAD --numstat -- tests/integration/test_service.py tests/integration/test_service_prune.py tests/integration/test_service_mcp.py tests/integration/test_loop_status.py tests/integration/test_mcp_http.py tests/integration/test_mcp_edits.py tests/e2e/test_cli_run.py tests/e2e/test_cli_run_mcp.py tests/e2e/test_cli_status.py tests/e2e/test_cli_status_problems.py` | `0	1`, `0	2`, `0	3`, `0	5`, `0	2`, `0	1`, `0	1`, `0	3`, `0	1` and `0	6` for those files, in that order |
| `git status --short` | only the Scope paths |

### Searches

Each prints nothing.

```zsh
git grep --untracked -n -E 'import (socket|ssl|http|urllib|requests|httpx)([^A-Za-z_]|$)|from (socket|ssl|http|urllib|requests|httpx)([^A-Za-z_]|$)' -- src
git grep --untracked -n -E 'print\(|logging|logger|warnings\.warn' -- src ':!src/docket/cli.py'
git grep --untracked -n -E 'datetime\.now|datetime\.utcnow|date\.today|time\.time\(|from docket\.(clock|ids) import' -- src ':!src/docket/clock.py'
git grep --untracked -n -E 'pragma: no cover|noqa' -- src/docket/reminders.py src/docket/service.py src/docket/store.py src/docket/_store_posts.py src/docket/_store_digests.py src/docket/reads.py src/docket/mcp_server/server.py src/docket/views.py
git grep --untracked -n -E '^[[:space:]]+(from|import) docket' -- src/docket/reads.py src/docket/mcp_server/server.py src/docket/reminders.py src/docket/service.py src/docket/store.py src/docket/views.py
git grep --untracked -n -E 'claim_posts|claim_digest|release_post|release_digest|mark_post_sent|mark_digest_sent' -- src ':!src/docket/reminders.py' ':!src/docket/store.py' ':!src/docket/_store_posts.py' ':!src/docket/_store_digests.py'
git grep --untracked -n -E '\.key|secret|token' -- src/docket/reads.py
git grep --untracked -n -E 'post\.key|digest\.key|claimed\.key|send\.key' -- src/docket/reads.py src/docket/mcp_server/server.py
git grep --untracked -n -E 'CLAIM_MINUTES|stale_before' -- src ':!src/docket/reminders.py' ':!src/docket/store.py' ':!src/docket/_store_posts.py' ':!src/docket/_store_digests.py'
git grep --untracked -n -E 'Discord|discord' -- src
git grep --untracked -n -E 'ALTER TABLE|CREATE TABLE|MIGRATION_9' -- src/docket/_store_posts.py src/docket/_store_digests.py src/docket/reads.py src/docket/mcp_server/server.py
git grep --untracked -n -E 'ids\.new_id' -- src/docket/reads.py src/docket/mcp_server/server.py src/docket/views.py src/docket/service.py
```

Q7 (`\.key|secret|token` in `reads.py`) and Q8 (a send's `.key` read in either new module) are the two that pin the architect's decision that no retry key reaches Hermes in this phase. Both look for an attribute access, so the `sorted(key=...)` that requirement 6's digest ordering needs matches neither, and the `request_key` arguments of the five existing write tools match neither. Q10 pins that no Discord text survives anywhere under `src`.

## Corrections

**2026-12-23, before the coder ran.** An independent verifier ran the Start command with real tools and got `2 failed, 2199 passed, 28 xfailed`: the sum was right but two strict `xfail` markers covered tests that already pass today, and a strict XPASS is a failure. Three defects were fixed in `tests/` and in the counts here and in the guide; no requirement changed and nothing under `src/` was touched.

1. **`test_loop_status.py::test_loop_status_lines[none]` XPASSed.** The one function-level marker covered all six ids, but the `none` case asserts `["Reminder loop: no pass recorded yet"]`, which prints neither `sent` nor `queued` and is unaffected by requirement 10. The marker is now five `marks=pytest.mark.xfail(reason=MARK_4B, strict=True)` arguments inside `pytest.param(...)`, one per changed id, and the `none` case carries none: it is an ordinary passing test before and after. That file's markers go from 1 to 5 and its numstat row from `0	1` to `0	5`.
2. **`test_service_prune.py::test_the_prune_job_opens_its_own_store_in_its_own_thread` XPASSed.** Its re-pinned assertion (`PRUNES in opened_in` and `set(opened_in) <= {LOOP, PRUNES}`) is already true today, when `notifier=None` starts no loop thread and only the prune job opens a store. It is now `sorted(opened_in) == [LOOP, PRUNES]`, which fails today with `assert ['docket-prune'] == ['docket-loop', 'docket-prune']` and passes once requirement 4 starts the loop. It is deterministic because `_loop` calls `store.open_store` before it looks at the stop event, and `run_service`'s `finally` joins that thread before it returns, so both opens have happened exactly once by the assertion. Its marker count is unchanged at 2.
3. **`test_mcp_outbox.py`'s `queue_post` call was not `ruff format` clean.** The call in `plant_post` was split across three lines but fits in 98 characters, so the formatter collapses it; it is now one line. Every other file written or edited for this phase was hand-checked again for the same fault (no shell): the two remaining split calls, `queue_post` in `test_queued_sends_list.py` (108 characters collapsed) and `queue_digest`'s signature in `test_reads_outbox.py` (118), are both too long to collapse, and every multi-line collection that could collapse carries a magic trailing comma.

**New counts** (arithmetic from N = 2229, still not run): the re-pinned markers are **25** (21 + 4 from defect 1) and the markers in all are **57**; the re-pinned tests are **29** (30 − the `none` case, which is now a plain pass); the Start command shows **`2200 passed, 29 xfailed`** (2200 = 2199 + 1, 29 = 30 − 1, sum 2229). The counts after the coder is done are unchanged: at least 2229 passed with every marker gone, and at least 2261 in the full check.

**2026-12-23, after the coder implemented the phase.** Everything the coder built passed (Start `2200 passed, 29 xfailed`, `check.py` 2261 passed, coverage 100%), and it stopped on two defects in this package. Both are the architect's, not the implementation's; no requirement 1 to 12 changed.

4. **The probe could not see the task it created.** `probe-04b.py` started the child, waited for the web port, and only then posted an overdue task through the intake API. The loop's first pass always finishes before uvicorn opens the port, so the task was picked up by the **second** pass, `reminders.LOOP_SECONDS` (30) later, while `Child.queued()` waited 20 seconds: both checks failed with `the child queued no notice and digest within 20 seconds`. The probe now does what `probe-05g.py` does (`probe-05g.py:75-79`): the child creates the task itself, through `open_store(get_settings())`, **before** `app(["run"])`, with a deadline 60 hours in the past, so the loop's first pass already has something to queue. The intake POST, `BODY` and `Child.post_task` are gone with it; intake is covered by `probe-04a.py` and `probe-05g.py`, and dropping it also removes this package's dependence on the intake API accepting a past deadline, which was an open item. 60 hours is the same margin 5g chose: `deadline + 720 minutes <= today's midnight slot` holds whatever hour the probe runs at, so the digest is queued too. No fixed sleep was added and the probe is still 127.0.0.1-only with an in-memory keychain and throwaway folders. The guide's Probe section now states the order and says that this failure text means the loop is not queuing, not that the wait is short.
5. **Search Q10 could not pass.** `src/docket/notifier.py:3-4` still promised a Discord implementation of `Notifier`, a Phase 3d docstring the 2026-12-22 decision retired, so `git grep -E 'Discord|discord' -- src` matched however correct the code was. Of the two ways out — exempting the file or fixing the docstring — fixing it is right: the search exists to prove the app has no chat-service path, and a docs line that contradicts the decision is exactly what it should catch. **Requirement 13** now gives the two replacement lines verbatim, `src/docket/notifier.py` joins the Scope table, it is removed from the pinned "must not change" diff, and a new gate (`G9b` in the guide) requires `git diff HEAD --numstat -- src/docket/notifier.py` to print `2	2`. No code in that file changes, so no coverage or behaviour gate moves.

**2026-12-23, after the phase passed verification.** Spot check S10 was run as a mutation and **did not fail**: sorting `queued_sends` by `(number, kind_rank, queued_at)` instead of `(queued_at, kind_rank, number)` still passed `test_sends_come_back_oldest_first`, because that test's only post and only digest are each row number 1 in their own table, so the kind tiebreak alone reproduces the expected order. The requirement 6 ordering was correct in the implementation; the given test was too weak to prove it.

6. **A given test could not tell the ordering keys apart.** `tests/integration/test_reads_outbox.py` gains a ninth test, `test_sends_sort_by_time_then_kind_then_number`, with **no** marker, because the code already exists and it must pass as it stands. A new test rather than an edit of `test_sends_come_back_oldest_first`: that file is committed with its markers and the coder has already removed them, so touching a given test now would blur whose change is whose in the numstat gate. It queues four sends whose time order and number order disagree — post `p1` at `now − 10 min`, post `p2` at `now − 50 min` (older, higher number), digest `d1` at `now − 30 min`, digest `d2` at `now − 10 min` (same instant as `p1`, higher number) — and pins the order `p2, d1, d2, p1`, which is requirement 6's rule read straight off: oldest first, a digest before a post queued at the same instant, row number last. Two digests need two days (`store.queue_digest` refuses a second digest for one day, `store.py:878-879`) and two posts need two tasks, so the test makes both. Against `reads.py:122-160` the expected list is what the real key produces; under the S10 mutation the key becomes `p1 (1, 1, −10)`, `p2 (2, 1, −50)`, `d1 (1, 0, −30)`, `d2 (2, 0, −10)`, which sorts to `d1, p1, d2, p2` and fails at the first element. A looser mutation that drops the kind tiebreak fails it too: the `now − 10 min` tie then falls to insertion order, which is `p1` before `d2` because posts are appended first.

**New counts** for item 6: the given test count is **33** (32 marked plus this one); the marker counts do not move (32 new, 25 re-pinned, 57 in all) because the new test carries none; `check.py` must now show at least **2262** (2261 + 1); the four-file run shows **33 passed**; and `git diff HEAD --numstat` for `test_reads_outbox.py` is **`17	8`** (15 lines of test plus the two blank lines before the next function, against the 8 markers removed). G1 does not move: it ignores all four files.

**What to run again** for defects 4, 5 and 6 (`docs/phase-conventions.md`, "When you are run again after a stop or a FAIL"). Item 6 needs no code change at all: re-run the four-file given test command (now `33 passed`), `.venv/bin/python scripts/check.py --first core` (now at least 2262) and `git diff HEAD --numstat -- tests/integration/test_reads_outbox.py` (now `17	8`), and nothing else. For defects 4 and 5: `.venv/bin/python docs/verification/probe-04b.py`, now expected to end `FAILURES 0`; the Q10 search `git grep --untracked -n -E 'Discord|discord' -- src`, now expected to print nothing; `git diff HEAD --numstat -- src/docket/notifier.py`, expected `2	2`; `git status --short`, which now legitimately lists `src/docket/notifier.py`; `.venv/bin/python scripts/check.py --first core` once more, because a file under `src/` changed; and `.venv/bin/python scripts/check_reports.py --phase 4b`. Nothing else in the package moved, so the other gates stand as already measured. Update the existing `## Phase 4b:` entry in `docs/progress.md` in place — never add a second one — and drop its follow-up line saying Q10 cannot pass, which requirement 13 resolves.
