# Phase 4d: Snoozing a task's reminders

## Goal

Give Hermes the last tool of Stage 4: a keyed `snooze_task` that quiets one task until an instant the owner named. It voids every pending reminder of that task that would fire before the instant and plans **exactly one** in its place, keeping the kind of the last one it replaced. The delay comes either as `minutes` or as an absolute `until` in the deadline's `{date, time, time_zone}` shape, exactly one of the two, and is 5 to 1440 minutes from now either way. Nothing here moves a deadline, a work time or a state, writes an audit row, adds a column or a setting, or changes a send. Thirteen tools in all, over both transports.

Sections: `core`. The `tooling` section runs in the full check.

Follow `docs/phase-conventions.md`. N is **2302**, the tests Phase 4c left passing (review `docs/reviews/phase-04c-claim-and-acknowledge.md`, line 4). This phase's five re-pins all convert a test that passes today; none adds a parametrize case, so N is 4c's count unchanged.

Start: `.venv/bin/python -m pytest --no-cov -q` must show `2297 passed, 60 xfailed`, 0 failed. Both new given test files import cleanly against today's code, so **nothing is ignored**: 2302 − 5 converted = 2297 passing, and 5 converted + 55 given = 60 xfailed. `passed + xfailed` is **2357**, which was also the count the finished phase first reached; Corrections item 2 then added three tests, so the floor is now 2360. The architect could not run pytest (no shell): if the split differs, the sum must still be 2357 with 0 failed, and you report the real split in your progress entry as a deviation.

## Facts

- **A reminder row cannot be moved.** `schema.py`'s `reminders` table carries two triggers: `reminders_are_never_removed` aborts every `DELETE`, and `reminder_plans_are_immutable` aborts every `UPDATE OF number, task, kind, fire_at, planned_at` (`src/docket/schema.py:148-171`). The only way to change a plan is to void rows and insert new ones, which is what `core._replace_reminders` does for a deadline or work-time edit (`src/docket/core.py:432-447`).
- **Voiding is already by task, kind and state.** `Store.void_reminders(task_id, *, at, kinds=None)` (`src/docket/store.py:512-527`) validates the kinds, defaults to `domain.REMINDER_KINDS`, and calls `_store_reminders.void_reminders`, whose SQL is `"UPDATE reminders SET voided_at = ? WHERE task = ? AND sent_at IS NULL AND voided_at IS NULL AND kind IN (...)"` (`src/docket/_store_reminders.py:34-39`). It has **no** `claimed_at IS NULL` clause, so a claimed but unsent reminder is voided today as well.
- **Pending means `sent_at IS NULL AND voided_at IS NULL`**; `fire_at`, `planned_at`, `claimed_at`, `sent_at` and `voided_at` are the row's whole state, and `Store.reminders(task_id)` returns every row of a task in row-number order (`store.py:529-536`). `Reminder` carries `id`, `task_id`, `kind`, `fire_at`, `planned_at`, `claimed_at`, `sent_at`, `voided_at` (`store.py:92-101`).
- **The planner's shape.** `plan_reminders(task, now)` gives a work time one `start` row, and a deadline a `before` row an hour ahead (or a `due_soon` row at `now` when less than an hour remains), a `due` row, and seven `late` rows at `LATE_MINUTES = (30, 60, 120, 180, 240, 480, 720)` minutes past it (`src/docket/reminder_plan.py:8`, `:30-49`). `PlannedReminder(kind, fire_at)` is the insert's input (`:24-27`), and `Store.insert_reminders(task_id, plans, *, at)` requires every `fire_at` to have `tzinfo is UTC` (`store.py:501-510`, `:538-571`).
- **One due row means no "Missed" line.** `reminders._send_due` builds one post per task from that task's due rows, with `kind=due[-1].kind` and `missed=sum(row.fire_at > row.planned_at for row in due)` (`src/docket/reminders.py:32-39`), and `views.notice_text(kind, missed)` prints `Missed while docket was offline: N reminders.` only when `missed >= 2` (`src/docket/views.py:166-179`). So a single replacement row can never produce that line.
- **The keyed write pattern.** `writes._edit` calls `core.edit_task_once` and turns `CoreError` into `WriteRefused(error.code)` (`src/docket/writes.py:84-90`); every `writes` function hard-codes `client="agent"` and passes a `request` dict of the **raw** arguments. `core.edit_task_once` (`core.py:186-221`) checks the client, `_check_key`, then `_check_values`, then reads `clock.now()` **once**, then opens `store.transaction()` (`BEGIN IMMEDIATE`), looks up `store.request_key(client, key)`, returns `Outcome(task, False)` on a replay whose `request` compares equal by `serialization.canonical_json`, raises `KEY_REUSED` otherwise, applies the change, and inserts the key row — a no-op included.
- **Parsing a deadline is one function.** `writes.parse_deadline(value)` (`writes.py:20-31`) requires a dict whose key set is exactly `{"date", "time", "time_zone"}`, parses with `parsing.parse_date`/`parse_time` and builds through `deadlines.make_deadline`, raising `WriteRefused(INVALID_DEADLINE)` for every failure. A `time` of `None` becomes `deadlines.DEFAULT_TIME`, **17:00**, with `time_given=False` (`src/docket/deadlines.py:8`, `:79-88`). `deadlines._instant` converts the local wall time with `ZoneInfo(zone)` and `fold=0` and returns `astimezone(UTC)`, and `_require_zone` refuses a zone outside `domain.zone_names()`.
- **Every core code needs a sentence.** `tests/unit/test_refusal_sentences.py:52-63` walks every public upper-case string constant of `docket.core` and requires `views.refusal_text` to answer a sentence that starts upper-case and ends with a full stop; `test_every_core_refusal_names_a_code_constant` (`:66-76`) requires every `CoreError(...)` in `core.py` to be raised with a named constant. A new code without a sentence in `views._REFUSALS` (`views.py:128-145`) breaks both. Neither test pins a count or an exhaustive set, so adding one code and one sentence keeps them passing untouched.
- **The server.** `build_server(settings)` registers twelve tools; the five keyed write tools are registered in one loop over `((create_task, CREATE_TASK), (complete_task, COMPLETE_TASK), (cancel_task, CANCEL_TASK), (change_deadline, CHANGE_DEADLINE), (plan_work_time, PLAN_WORK_TIME))` with `changes = ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=True, open_world_hint=False)` (`src/docket/mcp_server/server.py:429-463`). The `write(call, *arguments, **keywords)` helper opens a store, catches `writes.WriteRefused` as `ToolError(error.code)`, closes in `finally` and answers `TaskChangeResult` (`:347-355`). `DeadlineInput(BaseModel)` with `extra="forbid"` already holds `date: str`, `time: str | None`, `time_zone: str` (`:107-110`), and `change_deadline` passes `deadline.model_dump()` through.
- **Nothing in the CLI shows a reminder.** `views.task_detail` prints id, title, State, Due, Work, Source, optional Link, Created and Updated (`views.py:60-105`), and `views.loop_status_lines` shows only the pass, the failures and the queue (`:193-206`). No CLI output names a reminder time, so a snooze changes no CLI text and re-pins no CLI test.
- **Five test cases pin the tool set**, all exact literals, all unparametrized: `tests/integration/test_mcp_outbox.py:130` (`TWELVE`), `tests/integration/test_mcp_claims.py:127` (`TWELVE` plus a local `INSTRUCTIONS`), `tests/integration/test_mcp_edits.py:103-116` (an inline list plus a local `INSTRUCTIONS`), `tests/integration/test_mcp_http.py:239` and `:273` (`TOOLS`). `tests/integration/test_mcp_server.py:45-53` compares `built.instructions` against `module.INSTRUCTIONS`, so it follows a rewrite by itself; `test_mcp_writes.py:79` and `test_mcp_server.py:57` are subset checks. Nothing asserts `len(tools)`.
- **`docs/architecture.md` is wrong about snooze in two places.** `:195` says it "moves only the next reminder (by `DOCKET_SNOOZE_MINUTES`, default 30)", and the tool table at `:239` says `snooze_task(id, minutes, request_key)` "moves the next reminder only". No `DOCKET_SNOOZE_MINUTES` exists in `src/` and `config.Settings` has no snooze field; both lines were written for the retired Discord Snooze button.
- `schema.MIGRATIONS` has 8 entries and `SCHEMA_VERSION` is 8 (`schema.py:271-281`). `scripts/critical_modules.txt` already lists every module this phase touches: `domain.py`, `views.py`, `core.py`, `writes.py`, `store.py`, `_store_reminders.py` and `mcp_server/server.py`.

## Owner's decisions

**2026-12-27, the ten answers:**

1. **A snooze means quiet until `now + minutes`**: void every pending reminder of the task that would fire before that instant and insert exactly **one** replacement there; reminders after it are untouched. The digest is unchanged and out of scope: it reads deadlines, not reminders, so a snoozed task still appears in it.
2. **The duration is an argument**, not a setting.
3. **5 to 1440 minutes**, as `domain.SNOOZE_MINUTES_MIN` and `domain.SNOOZE_MINUTES_MAX`, refused with a new code `invalid_snooze`.
4. **Not as recommended:** the tool **also** accepts an absolute instant, in the shape `change_deadline` already accepts, as an **alternative** to `minutes`; exactly one of the two must be given. Following `change_deadline`'s parsing and validation, so there is one set of rules. The architect settles the argument shape, both-or-neither, the conversion, the bounds, DST and the date-only default, and the canonical request JSON.
5. **No migration**; `schema.MIGRATIONS` stays at 8.
6. **No audit row.**
7. **Refusals** are `unknown_task` and `task_ended`; a task with no pending reminder before the instant is a **no-op** answering `changed: false`.
8. **`core.snooze_reminders_once(...)`** beside the other "once" functions, with a thin `writes.snooze_task` and client `"agent"`.
9. **`TaskChangeResult`** is reused; no new output model.
10. **Not as recommended:** `docs/architecture.md:195` goes in the coder's Scope with the replacement sentence given verbatim, and the file joins the diff gates. `INSTRUCTIONS` is rewritten once for thirteen tools, re-pinning the two local `INSTRUCTIONS` literals inside the five tool-list re-pins.

## Architect's decisions

- **The argument shape is `minutes` **or** `until`, both optional, exactly one given.** `minutes: int | None = None` and `until: DeadlineInput | None = None` on the tool, so "neither" reaches the handler instead of being rejected by the JSON schema: both-or-neither is then one testable refusal, `invalid_snooze`, rather than two different failures at two different layers. `DeadlineInput` is reused unchanged, so `until` has exactly `change_deadline`'s keys and `extra="forbid"` still rejects an unknown one.
- **One code for every bad snooze argument.** `invalid_snooze` covers both-or-neither, a `minutes` that is not a whole number, and every malformed `until` — including a bad date, an unknown zone, an extra key and a missing key, which `parse_deadline` itself calls `invalid_deadline`. `writes.parse_snooze` catches that refusal and re-raises `invalid_snooze`, so Hermes gets one code for "your snooze arguments are wrong" and the deadline code keeps meaning "your deadline is wrong". A task that does not exist still answers `unknown_task` and an ended one `task_ended`, as answer 7 says.
- **The bounds are one rule, measured from `now` in both forms**: `SNOOZE_MINUTES_MIN <= target - now <= SNOOZE_MINUTES_MAX` as a `timedelta` comparison, with the edges inclusive. The `minutes` form satisfies it by construction when `minutes` is in range; the `until` form is checked against the same two numbers, so "tomorrow at 9" more than a day away and any instant already past are both `invalid_snooze`. One rule, one pair of constants, no second notion of "too far".
- **A date with no time means 17:00**, because `until` goes through `parse_deadline` and `deadlines.make_deadline` unchanged, which is exactly what answer 4 asked for ("one set of rules"). It is stated in the tool description so Hermes is not surprised, and the 5-to-1440 bound turns a nonsensical date-only value into a plain refusal. Re-implementing the parse to default to something else would be a second set of rules.
- **DST and zones are the deadline's rules, not new ones.** `until` is converted by `deadlines._instant` with `fold=0` and `astimezone(UTC)`, so an ambiguous local time resolves to the earlier offset and a non-existent one maps through the pre-transition offset, exactly as a deadline at the same wall time would. The stored target is therefore always a UTC instant, which is also what `insert_reminders` requires.
- **The core call takes one resolved value, `wait: int | datetime`.** `writes.parse_snooze` resolves the pair to minutes (an `int`) or the instant itself (an aware UTC `datetime`); core branches on which it got. Passing both down as `minutes=None, until=None` would give core a both-or-neither branch that `writes` can never reach, and an unreachable branch in a critical module cannot be covered. Core still re-checks what it is handed (`type(wait) is int`, or a `datetime` whose `tzinfo is UTC`), exactly as `_check_values` re-checks a `Deadline` that `writes` already parsed.
- **The bounds are checked inside the transaction, after the key lookup.** A retry of an `until` snooze can arrive after the instant it named — Hermes replays a step whose answer it lost — and the request is word for word the one that was stored. Checking the bounds before the replay would answer `invalid_snooze` to a call whose first answer is on file, which breaks the keyed contract that "the same key with the same arguments returns the first answer". Shape is still checked first, in `writes`, because a replay with the same arguments passes it by definition.
- **The replacement keeps the kind of the last reminder it replaced** — the row with the greatest `fire_at` among those voided, and where two share it, the one the store returns last. That is the message the owner postponed, so a snoozed overdue task says "This is late." again and a snoozed work time says "Time to start.". It also needs no new kind: `reminders.kind` is CHECK-constrained to the five the planner uses, and a sixth would mean a migration, which answer 5 rules out.
- **Exactly one row is inserted, not a fresh plan.** Re-planning the task would restore reminders the owner just silenced and, when several came due at once, would make the next notice read "Missed while docket was offline: N reminders." One row keeps `missed` at 1 and the notice at one line.
- **The strictly-earlier rule.** A reminder whose `fire_at` equals the target is left to fire: the owner asked for quiet *until* that instant, not past it. `before=target` means `fire_at < target` in SQL and in the rows the call reads.
- **A claimed but unsent reminder is snoozed too**, because `void_reminders` has never excluded a claim. The notice already queued for it then has no live reminder, so `claim_sends` passes it over and the loop marks it sent on a later pass — exactly what a deadline change does to a queued notice today. This is the one visible interaction with the outbox, and it is the quiet the owner asked for.
- **No new SQL file and no new module.** `_store_reminders.void_reminders` gains one optional clause and `Store.void_reminders` one optional argument; the logic lives in `core.py` beside the other "once" functions, as answer 8 says, so a snooze goes through the same transaction, the same key table and the same refusal vocabulary as every other change to a task. `critical_modules.txt` needs no new line because every module touched is already on it.
- **No audit row, and nothing on the task changes.** A snooze calls neither `store.update_task` nor `store.append_audit`, so `tasks.updated_at` does not move and `audit_log.action` needs no new value — which is just as well, since widening its CHECK would mean a migration. The voided row with its `voided_at` and the new row with its `planned_at` are the record.
- **The architecture note is corrected in this phase, not left stale.** The owner put `:195` in Scope; `:239` is the same claim in the same file's tool table, so leaving it would make the document contradict itself. Both replacements are given verbatim in requirement 11. `docs/handoffs/langgraph.md:34` repeats the old wording too, but that file describes the other side's contract and belongs to the owner: it is named as a follow-up, not Scope.
- **The probe plants a task whose reminders are all in the future**, so the loop's first pass queues nothing and the snooze is visible as a plain change of the pending plan. `probe-04c.py` waited for a queue because 4c needed one; waiting here would hang.

## Requirements

1. **The bounds live in the domain.** `src/docket/domain.py` gains `SNOOZE_MINUTES_MIN = 5` and `SNOOZE_MINUTES_MAX = 1440`, beside the other policy constants, and nothing else re-states either number.
2. **One new refusal code, with its sentence.** `src/docket/core.py` gains `INVALID_SNOOZE = "invalid_snooze"` and `src/docket/writes.py` gains `INVALID_SNOOZE = "invalid_snooze"`, mirroring how `INVALID_DEADLINE` and `INVALID_WORK` already appear in both. `src/docket/views.py`'s `_REFUSALS` gains exactly one entry, `"invalid_snooze": "A snooze is 5 minutes to 24 hours from now."`, so `views.refusal_text("invalid_snooze")` answers that sentence and `tests/unit/test_refusal_sentences.py` keeps passing untouched.
3. **The store can void by time.** `Store.void_reminders(self, task_id: str, *, at: datetime, kinds: Collection[str] | None = None, before: datetime | None = None) -> None` passes `before` to `_store_reminders.void_reminders`, whose statement gains `AND fire_at < ?` **only** when a `before` is given. The kind validation, the `sent_at IS NULL AND voided_at IS NULL` clause and the `_require_write`/`_require_task` checks are unchanged, no `claimed_at` clause is added, and every existing caller (`core._replace_reminders`, `core._apply_state`) keeps its present behaviour by passing no `before`.
4. **Parsing the pair.** `src/docket/writes.py` gains `parse_snooze(minutes: object, until: object) -> int | datetime`:
   1. unless exactly one of the two is `None`, raise `WriteRefused(INVALID_SNOOZE)`;
   2. when `until` is `None`: unless `type(minutes) is int`, raise `WriteRefused(INVALID_SNOOZE)`; answer `minutes`;
   3. otherwise answer `parse_deadline(until)`'s instant (`.at`), raising `WriteRefused(INVALID_SNOOZE)` in place of the `WriteRefused(INVALID_DEADLINE)` that `parse_deadline` raises for a bad date, a bad time, an unknown zone, a non-dict, a missing key or an extra key. `parse_deadline` itself is unchanged, and the `Deadline` it answers is never `None` here, so no branch handles that case (use `typing.cast`, as `core.py` already does; no `pragma` and no `noqa`).
5. **The thin write.** `src/docket/writes.py` gains `snooze_task(store: Store, task_id: object, *, minutes: object, until: object, request_key: object) -> Outcome`. A `task_id` that is not a `str` raises `WriteRefused(UNKNOWN_TASK)`, as `_change` does. It then calls `parse_snooze`, and calls `core.snooze_reminders_once(store, task_id, wait=<the parsed value>, client="agent", key=request_key, request={"tool": "snooze_task", "id": task_id, "minutes": minutes, "until": until})`, turning `CoreError` into `WriteRefused(error.code)` with `from None`. The `request` carries the **raw** arguments, with both keys always present and the unused one `None`, so two calls compare equal under `serialization.canonical_json` exactly when they asked for the same thing.
6. **The keyed core call.** `src/docket/core.py` gains `snooze_reminders_once(store: Store, task_id: str, *, wait: object, client: object, key: object, request: dict[str, object]) -> Outcome`, which does exactly this, in this order:
   1. unless `client` is a `str` in `_CLIENTS`, raise `CoreError(INVALID_CLIENT)`;
   2. `_check_key(key)`, raising `CoreError(INVALID_KEY)`;
   3. unless `wait` is an `int` (strictly: `type(wait) is int`) or a `datetime` whose `tzinfo is UTC`, raise `CoreError(INVALID_SNOOZE)`;
   4. read `clock.now()` **once**, through the module, as `at`;
   5. in **one** `store.transaction()`: look up `store.request_key(client, key)` and, when a row is found, answer `Outcome(store.task(found.task_id), False)` if `found.link_id is None` and `_same_request(found.request, request)`, else raise `CoreError(KEY_REUSED)`; then read the task, raising `CoreError(UNKNOWN_TASK)` when there is none and `CoreError(TASK_ENDED)` when its state is not open; then resolve the target (requirement 7); then change the rows (requirement 7); then `store.insert_request_key(client=client, key=key, request=request, task_id=task_id, link_id=None, at=at)` whether or not anything changed, and answer.

   Nothing in this function reads the clock twice, opens a second transaction, or raises a code outside `invalid_client`, `invalid_key`, `invalid_snooze`, `key_reused`, `unknown_task` and `task_ended`.
7. **What a snooze does to the rows.** Inside that transaction, with `at` the one clock read:
   1. the **target** is `at + timedelta(minutes=wait)` when `wait` is an `int`, and `wait` itself when it is a `datetime`;
   2. unless `timedelta(minutes=domain.SNOOZE_MINUTES_MIN) <= target - at <= timedelta(minutes=domain.SNOOZE_MINUTES_MAX)`, raise `CoreError(INVALID_SNOOZE)`; both edges are accepted, so 5 and 1440 minutes work and 4 and 1441 do not;
   3. the **rows** are the task's reminders with `sent_at is None`, `voided_at is None` and `fire_at < target` — strictly earlier, so a reminder exactly at the target is left to fire, and a claimed but unsent one is included;
   4. with no such rows, nothing is written to the `reminders` table and the answer is `Outcome(task, False)`;
   5. otherwise `store.void_reminders(task_id, at=at, before=target)` voids exactly those rows, then `store.insert_reminders(task_id, (PlannedReminder(kind, target),), at=at)` inserts **exactly one** row, where `kind` is the kind of the voided row with the greatest `fire_at` (on a tie, the one the store returns last); the answer is `Outcome(task, True)`.
8. **What a snooze never does.** It does not call `store.update_task`, `store.append_audit`, `ids.new_id`, `plan_reminders` or `_persist_plan`; it changes no task column, so `tasks.updated_at`, the state, the deadline and the work time are byte for byte what they were, and `store.audit(task_id)` gains no row. It voids no reminder at or after the target and none already sent, inserts no second row, and touches no post, digest, problem or loop row.
9. **The thirteenth tool.** `src/docket/mcp_server/server.py` gains, inside `build_server`, a handler with the signature `snooze_task(id: str, request_key: str, minutes: int | None = None, until: DeadlineInput | None = None) -> TaskChangeResult`, which passes `None if until is None else until.model_dump()` and calls `writes.snooze_task` through the existing `write` helper, so a `writes.WriteRefused` becomes `ToolError(error.code)` and nothing else. It is registered by adding `(snooze_task, SNOOZE_TASK)` to the existing loop over the keyed write tools, so it carries the same `changes` annotations (`read_only_hint=False, destructive_hint=False, idempotent_hint=True, open_world_hint=False`) and `structured_output=True`. No new pydantic model and no new `ToolAnnotations` object is added, and `DeadlineInput` is unchanged. The description is exactly:

   ```python
   SNOOZE_TASK = (
       "Quiet a task's reminders until later, when the owner asks for more time. Give minutes, 5 to "
       "1440, or until as {date, time, time_zone} with time null meaning 17:00; exactly one of the "
       "two. Every reminder due before then is replaced by one at that time, and the deadline and "
       "the work time never move. The same request_key with the same arguments returns the first "
       "answer."
   )
   ```
10. **The instructions.** `mcp_server.server.INSTRUCTIONS` becomes exactly this, written as seven adjacent string literals in the present style, joined with one space at each break:

    ```
    The owner's tasks in docket, and the reminders waiting to go out. list_tasks, get_task,
    list_sends and get_status only read. create_task, complete_task, cancel_task,
    change_deadline and plan_work_time change tasks once Conductor's step is approved, and each
    takes a request_key: the same key with the same arguments changes nothing twice. snooze_task
    takes one too and only quiets a task's reminders until a time the owner asked for; it moves
    no deadline. claim_sends, acknowledge and report_failed deliver what the reminder loop
    queued; a send is acknowledged with its own retry key, never a request_key.
    ```

    `SERVER_NAME` and all twelve existing descriptions are unchanged.
11. **The architecture note.** In `docs/architecture.md`, replace the bullet at `:195` with exactly:

    ```markdown
    - Snooze quiets a task until an instant the owner names: the keyed MCP tool `snooze_task(id, request_key, minutes or until)` voids every pending reminder that would fire before it and plans exactly one in its place, keeping the kind of the last one it replaced. The delay is 5 to 1440 minutes from now, whether it arrives as `minutes` or as an instant in the deadline's `{date, time, time_zone}` shape; the deadline, the work time and the state never move, no audit row is written, and there is no `DOCKET_SNOOZE_MINUTES` setting (Phase 4d).
    ```

    and the tool-table row at `:239` with exactly:

    ```markdown
    | `snooze_task(id, request_key, minutes, until)` | write (Phase 4d) | Keyed; exactly one of minutes and until; quiets the task's reminders until then and moves no deadline |
    ```

    Change no other line of that file.
12. **Same answers everywhere else.** The twelve existing tools keep their names, descriptions, annotations, input and output schemas and behaviour, and `list_sends`, `get_status`, `claim_sends`, `acknowledge` and `report_failed` are untouched. No migration and no schema change (`schema.MIGRATIONS` keeps its 8 entries); no new column, table, module, setting, problem code, audit action, reminder kind or dependency. `schema.py`, `config.py`, `problems.py`, `reads.py`, `sends.py`, `reminders.py`, `reminder_plan.py`, `cli.py`, `web.py`, `intake.py`, `service.py`, `mcp_http.py`, the guard, the listener, `docket install` and the plist are untouched, and `views.py` changes by requirement 2's one line alone. `scripts/critical_modules.txt` needs no change: every module this phase touches is already listed.
13. **Given markers.** The two new given files carry 35 strict `xfail` markers (`test_snoozing.py` 29, `test_mcp_snooze.py` 6) and the four re-pinned files 5 more (`test_mcp_outbox.py` 1, `test_mcp_http.py` 2, `test_mcp_edits.py` 1, `test_mcp_claims.py` 1), each one line with the reason `Phase 4d given test: remove this marker`. Delete all 40 once requirements 1 to 12 are done, and change nothing else in those files — not the `MARK_4D` constants, which stay as 4b's and 4c's did. Then append the progress entry for `## Phase 4d: Snoozing a task's reminders (YYYY-MM-DD)` to `docs/progress.md`.

## Given files

Already committed with this spec; never change them, except the markers of requirement 13.

| File | What it is |
|---|---|
| `tests/integration/test_snoozing.py` | New: the snooze through `writes` and `core` (29 functions, 7 of them parametrized, 40 tests) |
| `tests/integration/test_mcp_snooze.py` | New: the thirteenth tool in memory (6 functions, 1 parametrized, 15 tests) |
| `docs/verification/probe-04d.py` | The verifier's probe |

Re-pinned tests of earlier phases, each with one marker and the new expected value already written in:

| File | Test | Re-pinned because |
|---|---|---|
| `tests/integration/test_mcp_outbox.py` | `test_it_lists_the_twelve_tools_with_the_two_read_only_additions`, renamed `..._thirteen_...` | its `TWELVE` literal becomes `THIRTEEN` (requirement 9); the file's docstring says thirteen too |
| `tests/integration/test_mcp_claims.py` | `test_it_lists_the_twelve_tools_with_the_three_send_tools`, renamed `..._thirteen_...` | the same literal, **and** the file's `INSTRUCTIONS` copy is requirement 10's new text |
| `tests/integration/test_mcp_edits.py` | `test_it_lists_the_two_edit_tools_with_the_write_hints` | its inline tool list gains `snooze_task` **and** its `INSTRUCTIONS` copy is requirement 10's new text |
| `tests/integration/test_mcp_http.py` | `test_hermes_lists_the_twelve_tools_over_http`, renamed `..._thirteen_...`, and `test_a_call_carries_no_session_because_the_listener_is_stateless` | the file's `TOOLS` constant gains the name (2 markers, 2 tests) |

The given tests check that:

- the bounds are `domain.SNOOZE_MINUTES_MIN == 5` and `SNOOZE_MINUTES_MAX == 1440`;
- a snooze voids only the pending reminders earlier than the target and plans exactly one there, keeping the kind of the last one it replaced, leaving every later row byte for byte as it was, leaving a row exactly at the target to fire, and keeping each voided row's kind and time with `voided_at` set;
- exactly one reminder is due at the instant the snooze names, which is what keeps a notice to one line;
- 5 and 1440 minutes are accepted and 4 and 1441 are refused `invalid_snooze`, changing nothing;
- an `until` in the deadline's shape is accepted, a date with no time means 17:00, an instant is read in the zone it names, and an instant already past or more than a day away is refused;
- giving both `minutes` and `until`, giving neither, giving minutes that are not a whole number, and giving an `until` with a bad date, an unknown zone, an extra key, a missing key or no mapping at all are each refused `invalid_snooze`;
- an ended task answers `task_ended`, an unknown or non-string id `unknown_task`, an empty `request_key` `invalid_key`;
- a snooze with nothing due before it changes no row, answers `changed` false and still stores its key; the same key with the same request answers the first answer again for both forms; a different `minutes` **or** a different `until` under the same key is `key_reused`; and a replay is honoured after the instant has passed;
- a snooze moves no deadline, no work time and no task row, and writes no audit row, and reads the clock once;
- the core call refuses a client it does not know, and a `wait` that is neither whole minutes nor a UTC instant;
- a reminder already queued for Hermes is snoozed too, and the notice queued for it is no longer claimable;
- the server lists **thirteen** tools with requirement 10's instructions, requirement 9's description and the write hints; the input schema is `{id, request_key, minutes: integer|null, until: null|object}` requiring only `id` and `request_key`; `snooze_task` answers the task unchanged with `changed`, a retry answers `changed` false, `get_task` shows the one reminder the snooze planned and the same deadline; and ten refusals come back as `Error executing tool snooze_task: <code>`.

Given test count: **55** as first committed, every one of them failing against the code of the day, so both files were collected by the Start command and counted among its 60 xfailed. **Corrections item 2 adds three more to `test_snoozing.py`, making 58**; those three carry no marker, because they were written after the code existed.

## Tests to write

None are required: the given tests and the probe cover requirements 1 to 12 and every line and branch they add. If a private helper you add has a branch they miss, cover it in a new `tests/integration/test_snoozing_more.py`, named in Scope, never by changing a given test.

## Scope

| Path | Change |
|---|---|
| `src/docket/domain.py` | edit: requirement 1 |
| `src/docket/core.py` | edit: requirements 2, 6, 7, 8 |
| `src/docket/writes.py` | edit: requirements 2, 4, 5 |
| `src/docket/views.py` | edit: requirement 2, one line of `_REFUSALS` |
| `src/docket/store.py` | edit: requirement 3 |
| `src/docket/_store_reminders.py` | edit: requirement 3 |
| `src/docket/mcp_server/server.py` | edit: requirements 9, 10 |
| `docs/architecture.md` | edit: requirement 11, two lines |
| `tests/integration/test_snoozing.py` | delete the 29 markers only |
| `tests/integration/test_mcp_snooze.py` | delete the 6 markers only |
| `tests/integration/test_mcp_outbox.py`, `tests/integration/test_mcp_http.py`, `tests/integration/test_mcp_edits.py`, `tests/integration/test_mcp_claims.py` | delete the markers only (1, 2, 1, 1) |
| `tests/integration/test_snoozing_more.py` | create, only if you need it |
| `docs/progress.md` | append your entry |

`tests/sections.toml` needs no change: `core` takes every file the `tooling` patterns leave, and both new files are `tests/integration/*`.

## Out of scope

- The keyed `approve` tool, proposals and `list_proposals`: Stage 10. `list_events` and `check_availability`: Stage 8.
- Any change to the daily digest. It reads deadlines, not reminders (`reminders._past_last_late`), so a snoozed task still appears in the next digest; the owner ruled that out of scope. Do not touch `send_digest`, `queued_digests` or the digest's claim.
- Any change to the reminder loop, the sender, `claim_sends`, `acknowledge`, `report_failed`, `PassResult`, `LoopStatus`, `problems.py` or `service.py`. The interaction in requirement 7.3 is a consequence of voiding, not a change to those modules.
- Any migration, schema change, new column, table or setting, and any new reminder kind, audit action or client. If you believe one is forced, stop and report rather than write it.
- A snooze that moves the deadline or the work time; a per-task quiet window, quiet hours, a snooze count, a maximum number of snoozes, an un-snooze, or a record of who snoozed. There is no snooze column and no snooze row: the voided reminders and the one new reminder are the whole record.
- A CLI `docket tasks snooze`, an API route, a web page or any `docket status` line about snoozing. Nothing in `views.py` changes beyond requirement 2's sentence.
- `docs/handoffs/langgraph.md:34`, which repeats the old "moves the next reminder only" wording: it is the owner's file and is named as a follow-up.
- Rerunning or editing `docs/verification/probe-04a.py`, `probe-04b.py`, `probe-04c.py` or `probe-05g.py`: they are frozen with their phases.
- Any change to a given file beyond the markers, to `AGENTS.md`, `docs/decisions.md` or `docs/roadmap.md`.

## Rules that bite

- **Nothing without approval** (`AGENTS.md` rule 3). A snooze creates, changes and ends no task: it moves no state and no deadline. It is the owner's own answer to a reminder, relayed by Hermes, and it is approved the way every other write is — by arriving as a keyed call on the Hermes transport. That is also why it is a task change in `core` and not a quiet flag somewhere else: one path, one transaction, one key.
- **Only Hermes calls this tool** (`AGENTS.md` rule 9). The app cannot verify who Hermes's user is and does not try: the client is `"agent"`, as for every other MCP write, and the bearer token plus the 127.0.0.1 guard from 4a is the whole of the authentication. No actor named `hermes` is introduced.
- **No code path changes or ends a task on a timeout or from a calendar change.** A snooze is not a timeout: it only moves when the app next speaks.
- **Everything is retry-safe.** The same `request_key` with the same arguments answers the first answer, including after the instant has passed; a different request under that key is `key_reused`. A snooze never mints an id.
- **Time from one place.** `clock.now()` through the module, exactly once per call, in `core.snooze_reminders_once` alone; `writes` and the tool read no clock. Deadlines and targets are UTC instants plus a zone; no local time string is stored and the machine's zone is never used implicitly.
- **Error messages are constant text plus identifiers.** The six codes above are the whole error surface of this phase; no title, argument, zone, instant or library text is echoed, and `views.refusal_text`'s new sentence names no value.
- **Titles are untrusted** plain text: this phase reads none and renders none.
- **One transaction.** `Store.transaction` refuses to nest, so every read and write of the call lives in the one `BEGIN IMMEDIATE` block, and no helper may open a second.
- **Network.** Nothing here opens a socket; tests touch no network.
- **No telemetry, no logging, no print** outside `cli.py`.
- **Critical modules**: `domain.py`, `core.py`, `writes.py`, `views.py`, `store.py`, `_store_reminders.py` and `mcp_server/server.py` are all on the list; every line and branch you add is covered, with no `pragma: no cover` and no `noqa`.
- **Phase 5c's import rule**: no `docket` import inside a function in the modules you touch, and no new cycle.
- If you stop before finishing, still write the progress entry with a `Stopped:` first follow-up (`docs/phase-conventions.md`, "When you stop").
- Commands start with `.venv/bin/python`; no bare `python3`, `pytest` or `ruff`.

## Acceptance

| Command | Must show |
|---|---|
| the Start command above (before you start) | `2297 passed, 60 xfailed`, or any split whose `passed + xfailed` is 2357 with 0 failed |
| `.venv/bin/python scripts/check.py --first core` | last line `All checks passed.`; summary lists `tests (core): passed`; at least 2360 passed (N 2302 + 55 given + the 3 of Corrections item 2), 0 failed, 0 skipped, 0 xfailed; no warnings summary; every line of the `Sections:` table shows 0 failed |
| `.venv/bin/python -m pytest tests/integration/test_snoozing.py tests/integration/test_mcp_snooze.py --no-cov -q` | `58 passed` |
| `.venv/bin/python -m coverage report --include=src/docket/core.py,src/docket/writes.py,src/docket/views.py,src/docket/domain.py,src/docket/store.py,src/docket/_store_reminders.py,src/docket/mcp_server/server.py --fail-under=100`, right after `check.py` | exit 0, `TOTAL` at `100%` |
| `.venv/bin/python docs/verification/probe-04d.py` | every line ends in `ok`; last line `FAILURES 0` |
| `grep -c "^## Phase 4d: " docs/progress.md` | `1` |
| `.venv/bin/python scripts/check_reports.py --phase 4d` | `Reports OK.` |
| `.venv/bin/python -m pip list --format=freeze \| wc -l` | the same count as before this phase (`52` when Phase 5g measured it): no package is added. `\|` is a `|` in the command |
| `git diff HEAD --stat -- docs/verification/probe-04a.py docs/verification/probe-04b.py docs/verification/probe-04c.py docs/verification/probe-05g.py tests/fakes.py tests/support.py tests/conftest.py tests/sections.toml tests/mcp_cases.py tests/notifier_cases.py tests/unit/test_refusal_sentences.py tests/integration/test_mcp_server.py tests/integration/test_mcp_writes.py tests/integration/test_import_direction.py tests/integration/test_claiming_sends.py tests/integration/test_send_lookups.py docs/reviews AGENTS.md docs/decisions.md docs/roadmap.md pyproject.toml scripts/check.py scripts/critical_modules.txt src/docket/schema.py src/docket/config.py src/docket/problems.py src/docket/reads.py src/docket/sends.py src/docket/reminders.py src/docket/reminder_plan.py src/docket/cli.py src/docket/mcp_http.py src/docket/service.py src/docket/web.py src/docket/intake.py src/docket/deadlines.py src/docket/parsing.py` | no output |
| `git diff HEAD --numstat -- docs/architecture.md` | `2	2`: the two lines of requirement 11 and nothing else. Read the diff |
| `git diff HEAD --numstat -- src/docket/views.py` | `1	0`: requirement 2's one sentence |
| `git diff HEAD --numstat -- tests/integration/test_snoozing.py tests/integration/test_mcp_snooze.py` | `42	29` and `0	6` for those files, in that order. The 29 and the 6 are your deleted markers; the 42 insertions are the architect's three tests of Corrections item 2, committed after you started. Read the diff: those three functions and nothing else of yours may appear |
| `git diff HEAD --numstat -- tests/integration/test_mcp_outbox.py tests/integration/test_mcp_http.py tests/integration/test_mcp_edits.py tests/integration/test_mcp_claims.py` | `0	1`, `0	2`, `0	1` and `0	1` for those files, in that order |
| `git status --short` | only the Scope paths |

### Searches

Each prints nothing.

```zsh
git grep --untracked -n -E 'import (socket|ssl|http|urllib|requests|httpx)([^A-Za-z_]|$)|from (socket|ssl|http|urllib|requests|httpx)([^A-Za-z_]|$)' -- src
git grep --untracked -n -E 'print\(|logging|logger|warnings\.warn' -- src ':!src/docket/cli.py'
git grep --untracked -n -E 'datetime\.now|datetime\.utcnow|date\.today|time\.time\(|from docket\.(clock|ids) import' -- src ':!src/docket/clock.py'
git grep --untracked -n -E 'pragma: no cover|noqa' -- src/docket/core.py src/docket/writes.py src/docket/views.py src/docket/domain.py src/docket/store.py src/docket/_store_reminders.py src/docket/mcp_server/server.py
git grep --untracked -n -E '^[[:space:]]+(from|import) docket' -- src/docket/core.py src/docket/writes.py src/docket/views.py src/docket/domain.py src/docket/store.py src/docket/_store_reminders.py src/docket/mcp_server/server.py
git grep --untracked -n -E 'DOCKET_SNOOZE|snooze_minutes' -- src
git grep --untracked -n -E 'SNOOZE_MINUTES_(MIN|MAX)' -- src ':!src/docket/domain.py' ':!src/docket/core.py'
git grep --untracked -n -E 'ALTER TABLE|CREATE TABLE|MIGRATION_9|SCHEMA_VERSION =' -- src ':!src/docket/schema.py'
git grep --untracked -n -E '"snooze"|snooze' -- src/docket/schema.py src/docket/domain.py src/docket/problems.py src/docket/config.py
git grep --untracked -n -E 'ids\.new_id|append_audit|update_task|_persist_plan|plan_reminders' -- src/docket/writes.py src/docket/mcp_server/server.py
git grep --untracked -n -E 'void_reminders|insert_reminders' -- src ':!src/docket/core.py' ':!src/docket/store.py' ':!src/docket/_store_reminders.py'
git grep --untracked -n -E 'Discord|discord' -- src
git grep --untracked -n -E 'moves only the next reminder|moves the next reminder only' -- docs/architecture.md
```

Q6 pins that **no snooze setting is introduced in the code**. It searches `src` only, and it is case-sensitive on purpose, so the new `SNOOZE_MINUTES_MIN`/`MAX` constants do not match it while a `DOCKET_SNOOZE_MINUTES` setting or a `settings.snooze_minutes` field would. It must not be pointed at `docs/architecture.md`: requirement 11's mandated text names `DOCKET_SNOOZE_MINUTES` in order to say that no such setting exists, so the document is checked by Q13 instead, on the stale wording that must not survive. Q7 pins that those two constants are read only by `core.py`: no thin layer, no store file and no description re-derives the bounds. Q13 pins that neither stale claim is left in `docs/architecture.md`: the bullet's "Snooze moves only the next reminder" and the tool table's "moves the next reminder only" (requirement 11).

## Corrections

1. **2026-12-28, search 6 contradicted requirement 11 (architect's defect, found by the coder).** As first written, search 6 was `git grep --untracked -n -E 'DOCKET_SNOOZE|snooze_minutes' -- src docs/architecture.md` and had to print nothing — but requirement 11's verbatim replacement for `docs/architecture.md:195` ends "and there is no `DOCKET_SNOOZE_MINUTES` setting (Phase 4d)", which the literal `DOCKET_SNOOZE` matches. The two could not both be satisfied, and the coder was right to apply requirement 11 as written and stop rather than edit the mandated sentence to pass a search.

   **Requirement 11 is unchanged.** Search 6 now covers `src` only, and a new **search 13**, `git grep --untracked -n -E 'moves only the next reminder|moves the next reminder only' -- docs/architecture.md`, carries the other half of the intent: the stale claims the phase exists to remove. Both still print nothing. The searches are therefore Q1 to Q13, and the guide's Q6 row, its new Q13 row and its notes match.

   **What to re-run:** the two corrected searches above, and `.venv/bin/python scripts/check_reports.py --phase 4d`. Nothing else changed, so the gates, the probe and the spot checks stand as they ran. Update your existing `## Phase 4d:` entry in `docs/progress.md` in place — do not add a second one — by deleting its `Stopped:` follow-up line, since the stop is resolved; keep the counts and changed-file numbers as they are, and record this correction as a deviation line if you wish.

2. **2026-12-28, spot checks S3 and S11 did not bite (architect's defect, found by the coder's run).** Both mutations passed, so two requirements had no deciding test. The implementation is correct and unchanged; the gap was in the tests.

   - **S3** mutates the in-memory filter of `snooze_reminders_once` (`src/docket/core.py:417`) from `fire_at < target` to `<=`. That list decides only `changed` (`:419`) and the replacement's kind (`:422`); the voiding itself is `store.void_reminders(..., before=target)` (`:421`), whose own `AND fire_at < ?` the mutation never touches. `test_a_reminder_exactly_at_the_instant_is_left_to_fire` reads the **voided rows back from the store**, so it cannot see the change. It stays as a check of requirement 7.3's SQL half, which is what S19 mutates, and two new tests cover the in-memory half.
   - **S11** adds `store.update_task(task_id, at=at)`. `test_a_snooze_moves_no_deadline_no_work_time_and_writes_no_audit_row` freezes `clock.now()` at `NOW` for both the create and the snooze, so the mutation rewrites `updated_at` with the identical instant and nothing is observable. A third new test runs the snooze at a different instant.

   **Three tests are added to `tests/integration/test_snoozing.py`**, with no `xfail` marker, since the code they describe exists:
   - `test_a_reminder_exactly_at_the_target_is_not_counted_as_replaced` — a deadline 120 minutes out, snoozed by 120, so the `due` row sits **exactly** at the target while the last strictly-earlier row is the `before` at +60. Correct code plants a **`before`** at +120; under `<=` the `due` row joins the list, becomes the latest of it, and a **`due`** is planted instead. The test reads the newest row (`store.reminders(task_id)[-1]`), which is tie-proof where two rows share an instant.
   - `test_a_snooze_to_the_one_reminder_ahead_of_it_changes_nothing` — the same task snoozed by 60, straight onto its only candidate. Correct code finds nothing strictly earlier and answers `changed` false, writing no row; under `<=` it answers true, plants a row and voids nothing (the SQL is still strict), so the first assertion fails.
   - `test_a_snooze_at_a_later_clock_still_moves_no_task_row` — the clock is moved to `NOW + 10` before the snooze, as the replay test already moves it, and the stored task must still equal the one read before. Under S11's mutation `updated_at` becomes `NOW + 10` and the comparison fails. It also re-decides S10 at a second clock.

   **New counts:** 58 given tests (43 in `test_snoozing.py`, 15 in `test_mcp_snooze.py`), the `check.py` floor at least 2360 (2357 + 3), and `git diff HEAD --numstat -- tests/integration/test_snoozing.py` now `42	29`. Requirement 13's marker arithmetic is unchanged: the three tests carry none, so there are still 40 markers to delete and they are all gone.

   **What to re-run:** `.venv/bin/python scripts/check.py --first core` (at least 2360), the given-files command (`58 passed`), and the two numstat rows. The guide's S3 and S11 rows now name these tests; everything else, including the probe and the other eighteen spot checks, stands as it ran. Q9 pins that no reminder kind, audit action, problem code or setting was added for the snooze. Q10 pins that the snooze writes no audit row and re-plans nothing from the thin layers, and Q11 that only `core` and the store touch reminder rows.
