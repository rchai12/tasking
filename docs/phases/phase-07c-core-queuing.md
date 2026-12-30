# Phase 7c: Core queuing

## Goal

`docket.core` queues the calendar operations of every approved change in the same transaction
as that change, and still sends nothing. Create, a title edit, `change_deadline`,
`plan_work_time`, done, cancel and reopen each leave `calendar_queue` holding what the
calendar should next be told. Sign-in, the Calendar client and the drain thread stay in
later letters.

Sections: `core`.

Follow `docs/phase-conventions.md`. N is 2452, the total of Phase 7b's review
(`docs/reviews/phase-07b-calendar-planner.md:4`).

Start: `.venv/bin/python -m pytest --no-cov -q` shows at least `2452 passed, 33 xfailed` with no
`--ignore`. Both new files collect cleanly today: the unit test imports `new_event_id` inside
its body, and the integration file imports only names that already exist and stubs
`ids.new_event_id` with `raising=False`. The 33 are this phase's given cases, all marked.
Confirm that line before you change anything and say so in your progress entry.

## Facts

- **Every approved write already owns one transaction and one clock read.** `create_task`
  (`src/docket/core.py:66-96`), `change_state` (`:99-106`), `change_state_once` (`:109-139`),
  `edit_task` (`:165-184`), `edit_task_once` (`:187-222`) and `create_task_once` (`:281-331`)
  each call `clock.now()` once and then `with store.transaction()`. `add_link` (`:334-378`)
  and `snooze_reminders_once` (`:381-432`) do the same and are not calendar changes.
  `Store.transaction` is `BEGIN IMMEDIATE` and rolls back on any error (`src/docket/store.py:351-364`).
- **MCP done and cancel use the keyed path.** `writes.complete_task` and `writes.cancel_task`
  (`src/docket/writes.py:57-74`) call `core.change_state_once`. CLI `done` and `cancel` call
  `core.change_state` (`src/docket/cli.py:294`). Both reach `_apply_state`.
- **A no-op returns before extra writes.** `_apply_edit` returns when no field changed
  (`src/docket/core.py:266-267`). `_apply_state` returns when `_next_state` is `None`
  (`:147-148`). A keyed retry that finds the same request returns `changed` false
  (`:127-128`, `:207-209`, `:308-310`).
- **The planner is pure and already built.** `plan_events` (`src/docket/calendar_plan.py:108-117`)
  returns `()` for a cancelled task or one with neither a deadline nor a work time, otherwise
  the deadline event then the work event. A done title is `Done: ` plus the stored title
  (`:90-92`). `plan_operations` (`:130-146`) compares those events with `Linked` values and
  never reads an event id. `Linked` uses `start` and `end` (`:46-50`); `CalendarLink` uses
  `start_at` and `end_at` (`src/docket/store.py:150-151`). 7b left that mapping to 7c.
- **The queue already supersedes in place.** `queue_calendar_write`
  (`src/docket/store.py:1058-1117`) inserts or updates the `(task, kind)` row, keeping its
  `number`, its `event_id` and its `queued_at`, and setting `attempts = 0`, `next_try_at = at`
  and `claimed_at = NULL` (`src/docket/_store_calendar.py:29-44`). A delete needs title, zone,
  day, `start_at` and `end_at` all `None`. Writes need an open transaction (`store.py:657`).
- **`ids.new_id()` is 32 lowercase hex characters** (`src/docket/ids.py:4-5`), which
  `domain.valid_event_id` accepts (`src/docket/domain.py:74-79`). Hex is a subset of
  base32hex. There is no `new_event_id` today. Reminder and digest tests replace
  `ids.new_id` with a finite iterator (`tests/support.py:34-37`); a create that also drew
  from `new_id` would exhaust those lists. Owner choice 1A keeps the two sources apart.
- **`settle_calendar_write` never checks the claim** (`src/docket/store.py:1144-1166`): it
  deletes the queue row and writes or removes the link from whatever the row holds now.
  Re-queuing clears `claimed_at`. Nothing in `src/` calls settle today. Owner choice 3A
  leaves that lost-edit window to 7f.
- **Existing core tests do not read the calendar tables.** `tests/integration/test_core.py`
  pins one audit row on create (`:142-178`) and uses `fixed_times` with one moment per
  public write. An extra `clock.now()` raises `StopIteration`. The creation-transaction
  test watches `insert_task` and `append_audit` on tasks with no deadline
  (`tests/integration/test_creation_transactions_and_retries.py:61-76`).
- **Worked instants, from 7b.** `2026-11-20 17:00` in `America/New_York` is
  `2026-11-20 22:00Z`. A date-only deadline that day is an all-day event on `2026-11-20`.
  A timed deadline at `22:00Z` ends at `22:30Z`. `2026-03-08 04:30Z` is still
  `2026-03-07` in `America/New_York`.
- **`core.py` is already critical** (`scripts/critical_modules.txt:9`). `calendar_plan.py`
  is listed (`:40`). Every new line and branch in `core.py` must be covered.
- **Nothing in `src/docket/core.py` names the planner or the queue today.** The given
  tests and `docs/verification/probe-07c.py` name them; that is this package, not a caller.

## Owner's decisions

- **2026-12-29, the split.** 7c is `core` queuing only. 7d is `docket google-login` and
  promoting `httpx2`. 7e is the Calendar client. 7f is the `docket-calendar` drain thread.
- **2026-12-29, 1A.** Add `ids.new_event_id()`. Reminder keys and event ids stay separate.
  Existing tests stay as they are. The id rule in `AGENTS.md` gains one sentence, given
  verbatim in the Docs section. A later docs agent applies it. The 7c coder does not edit
  `AGENTS.md`.
- **2026-12-29, 2A.** Correct the outdated design docs with the exact text in the Docs
  section. `docs/decisions.md` moves `httpx2` to 7d. `docs/architecture.md` no longer calls
  the calendar tables planned, and its Ids paragraph names `ids.new_event_id()`.
  `AGENTS.md` gains the 1A sentence. A later docs agent applies those four replacements in
  three files. The 7c coder does not edit those files.
- **2026-12-29, 3A.** Do not fix the lost-edit problem in 7c. Re-queuing a row keeps its
  number and clears its claim, and settle never checks the claim, so a settle could drop a
  newer edit. Nothing calls settle until 7f. Record it as out of scope and required for 7f.
- **2026-12-29, existing tasks.** Editing or reopening a task that has no calendar link and
  no waiting row adds its events. Starting, finishing or cancelling it adds nothing.
- **2026-12-29, queue from day one.** Queue from day one. Sending everything on the first
  drain is later.
- **2026-12-29, defaults the owner did not object to.** If a calendar row cannot be queued,
  the task change rolls back too. An unsent insert stays an insert with its original event
  id. Cancelling before send queues a delete. If an edit returns a task to what the
  calendar already shows while a different write is waiting, the waiting row is replaced
  with the current values. Snoozing and adding an email link queue nothing. Queuing adds
  no audit row and no extra clock read.

## Architect's decisions

- **Pending rows count, not just links.** For each kind, what the calendar will show after
  the waiting row drains is the comparison target: a waiting `delete` means nothing, a
  waiting `insert` or `patch` means that row's values, and with no waiting row the link's
  values, or nothing.
- **An event that has never been written is never patched.** If `calendar_links` has no row
  for that kind, a desired event is an `insert`, even when a waiting insert already exists.
  A patch is only for a kind that already has a link, and a desired event whose kind has a
  link is always a `patch`, even when a waiting delete is what it replaces: the event is
  still in the calendar. `plan_operations` given "nothing" for that waiting delete would
  answer `insert`, so its answer cannot be used as it stands there.
- **The event id is sticky.** A waiting row or a link supplies the id. Only a kind with
  neither draws `ids.new_event_id()`.
- **An older task is one with no calendar link and no waiting row**, including a task
  created after this phase with neither a deadline nor a work time. Create always queues
  the events the new task wants. Start, done and cancel of an older task queue nothing.
  A title, deadline or work edit, and a reopen, of an older task queue every event the
  resulting task wants.
- **Start never changes a desired event.** `in_progress` plans the same events as `open`.
  After the older-task skip, start therefore queues nothing.
- **The adapter lives in `core`.** A private frozen record maps `CalendarLink.start_at` /
  `end_at` and a waiting insert or patch onto `Linked.start` / `end`. `calendar_plan.py`
  and `store.py` stay as they are.
- **`new_event_id` does not call `new_id`.** Each is `uuid.uuid4().hex`. Tests that replace
  `new_id` keep working.
- **No new critical-module line.** `core.py` is already listed. `ids.py` is not added.
- **Markers stay the 7b form.** Each given function carries one strict `xfail` whose reason
  is `Phase 7c given test: remove this marker`. The coder deletes those marker lines and
  nothing else in the given files. The spent `MARK` constant stays.
- **The design-doc replacements wait.** Requirements stay about code. The Docs
  section holds the exact sentences a later docs agent applies.

## Requirements

1. **`ids.new_event_id`.** `src/docket/ids.py` gains exactly this public function:

   ```python
   def new_event_id() -> str: ...
   ```

   It returns `uuid.uuid4().hex`, 32 lowercase hex characters, and
   `domain.valid_event_id` accepts every value it returns. It does not call `new_id`.
   Call it through the module (`ids.new_event_id()`, not `from docket.ids import new_event_id`).
   `new_id` is unchanged.
2. **Create queues the events the new task wants.** After a successful `create_task` or
   `create_task_once`, inside the same transaction and with the same `at`:
   - a date-only deadline queues one `deadline` `insert` whose `day` is the deadline's
     local date in the deadline's zone, with `start_at` and `end_at` `None`;
   - a timed deadline queues one `deadline` `insert` from `deadline.at` lasting
     `domain.DEADLINE_EVENT_MINUTES` elapsed minutes;
   - a work time queues one `work` `insert` from `work.start` to `work.end`;
   - both queue the deadline row then the work row;
   - neither queues nothing.

   Each new row's `event_id` is a fresh `ids.new_event_id()`. The title is the task title
   verbatim. The zone is the deadline's or the work time's own zone. A keyed retry that
   answers `changed` false queues nothing more and keeps the first event ids.
3. **An edit queues what the resulting open task wants.** After a successful `edit_task` or
   `edit_task_once` that changes a title, a deadline or a work time, the same transaction
   brings `calendar_queue` in line with `plan_events` of the updated task:
   - a kind that should exist and has no link is an `insert` (unsent insert stays an
     insert, same event id, current values);
   - a kind that should exist, has a link, and differs in title, zone, day, start or end
     is a `patch` with the link's event id. A change of zone alone, at the same instants,
     is a difference;
   - a kind that should not exist and has a link or a waiting insert or patch is a
     `delete` with that event id and with title, zone, day, `start_at` and `end_at` all
     `None`;
   - a kind whose waiting row or link already matches the desired values, and that has
     no waiting row whose values differ, queues nothing.

   If an edit returns a task to what the calendar link already shows while a different
   write is waiting, the waiting row is replaced with the current values (same number,
   same event id, claim cleared). A no-op edit queues nothing. An older task's first real
   edit queues every event the resulting task wants, as inserts with fresh event ids.
4. **Done, cancel and reopen.** After a successful `change_state` or `change_state_once`
   that actually changes the state, same transaction, same `at`. Both paths share
   `_apply_state` and the same calendar queuing:
   - done on a task that is not older queues a `patch` (or an unsent `insert`) whose
     title is `Done: ` plus the stored title, keeping each event id;
   - cancel on a task that is not older queues a `delete` for each kind that has a link
     or a waiting insert or patch, including when the insert was never sent;
   - reopen queues the events the reopened task wants. A kind with a link is a `patch`
     with the link's event id and the title without `Done: `, including when a delete of
     that event is still waiting. A kind with no link is an `insert`, with the waiting
     row's event id if one is still waiting, otherwise a fresh `ids.new_event_id()`;
   - start queues nothing;
   - done, cancel and start of an older task queue nothing;
   - reopen of an older ended task queues every event the reopened task wants.

   A repeat that leaves the state unchanged queues nothing. A keyed `change_state_once`
   retry that answers `changed` false queues nothing more and keeps the waiting row.
5. **What never queues, and what a failed queue does.** `snooze_reminders_once` and
   `add_link` leave `calendar_queue` and `calendar_links` as they were. Queuing writes no
   audit row and reads the clock no extra time: each public write still calls
   `clock.now()` once. If `queue_calendar_write` raises, the whole transaction rolls
   back: the task, its audit rows, its reminders and its request key are as they were,
   and no calendar row from that attempt remains. `cli`, `writes`, `intake` and the MCP
   server stay thin: they do not call `queue_calendar_write` or `plan_events`.
6. **The comparison uses pending rows and links.** `docket.core` reads
   `store.calendar_links(task_id)` and `store.calendar_writes(task_id)` and maps
   `start_at` / `end_at` onto the planner's `start` / `end`. It calls
   `calendar_plan.plan_events` (and may call `plan_operations`). It does not call
   `claim_calendar_writes`, `fail_calendar_write` or `settle_calendar_write`. It does
   not import HTTP, Google, OAuth or a token helper. `src/docket/calendar_plan.py`,
   `src/docket/store.py`, `src/docket/domain.py` and `src/docket/schema.py` are not
   touched.
7. **Tooling and coverage.** No dependency is added, no setting is added, and
   `pyproject.toml` is not touched. No `# pragma: no cover`. Every new line and branch
   in `src/docket/core.py` is covered. `scripts/critical_modules.txt` is not touched.
8. **Given markers.** `tests/unit/test_event_ids.py` carries 1 strict `xfail` marker and
   `tests/integration/test_calendar_core.py` carries 29, one per function, each with the
   reason `Phase 7c given test: remove this marker`. Delete all 30 once requirements 1
   to 7 are done, and nothing else in those files. Leave the `MARK` constant. Then
   append the progress entry for `## Phase 7c: Core queuing (YYYY-MM-DD)` at the end of
   `docs/progress.md`.

## Given files

Committed with this spec. Every given test is behind a strict `xfail` whose reason is
`Phase 7c given test: remove this marker`, and every one of those fails today.

| Path | What it is | Cases |
| --- | --- | --- |
| `tests/unit/test_event_ids.py` | new: `ids.new_event_id` | 1 |
| `tests/integration/test_calendar_core.py` | new: core queuing on every approved change | 32 |
| `docs/verification/probe-07c.py` | the verifier's probe | n/a |

Given test count: **33 cases** from **30 functions**. The thirty functions are
`test_new_event_id_is_valid_and_independent_of_new_id`,
`test_creating_a_task_with_a_date_only_deadline_queues_an_all_day_insert`,
`test_creating_a_task_with_a_timed_deadline_queues_a_thirty_minute_insert`,
`test_creating_a_task_with_a_work_time_queues_a_timed_work_insert`,
`test_creating_a_task_with_both_queues_deadline_then_work`,
`test_creating_a_task_with_neither_queues_nothing`,
`test_a_title_edit_after_settle_queues_a_patch`,
`test_a_deadline_change_after_settle_queues_a_patch`,
`test_a_work_time_change_after_settle_queues_a_patch`,
`test_done_after_settle_queues_a_patch_with_done_in_front`,
`test_cancel_after_settle_queues_a_delete`,
`test_reopen_after_a_settled_cancel_queues_an_insert`,
`test_an_unsent_insert_stays_an_insert_when_the_deadline_changes`,
`test_cancelling_before_send_queues_a_delete_with_the_same_event_id`,
`test_done_before_send_keeps_the_insert_and_prefixes_the_title`,
`test_an_edit_back_to_the_link_replaces_the_waiting_patch`,
`test_editing_an_older_task_queues_its_events`,
`test_start_done_and_cancel_of_an_older_task_queue_nothing` (ids `start`, `done`,
`cancel`),
`test_reopening_an_older_done_task_queues_its_events`,
`test_start_of_a_queued_task_queues_nothing_more`,
`test_snooze_and_an_email_link_queue_nothing` (ids `snooze`, `link`),
`test_a_repeat_change_queues_nothing_more`,
`test_a_failed_queue_rolls_the_task_change_back`,
`test_queuing_adds_no_audit_row`,
`test_the_all_day_date_follows_the_deadlines_zone_across_dst`,
`test_clearing_a_deadline_after_settle_queues_a_delete`,
`test_keyed_create_and_edit_queue_the_same_way`,
`test_in_progress_keeps_the_same_events_as_open`,
`test_keyed_done_after_settle_queues_a_patch` and
`test_reopen_while_a_delete_is_still_waiting_keeps_the_event_id`.

The date-only create also asserts the local date of `2026-11-21 02:00Z` in
`America/New_York` is still the 20th. The both-events create also asserts two distinct
event ids. The neither-create also adds a deadline and expects an insert. The older
start, done and cancel cases also take a later edit or reopen that must queue. The
deadline-change and work-time-change tests also settle and then change only the zone, to
`America/Chicago` at the same instants, and expect a patch. The done-after-settle test also
settles the done patch and reopens, and expects a patch with the plain title. The
cancel-after-settle test also reopens while the delete is still waiting, and expects a
patch with the same event id. The failed-queue test raises its own `QueueBroken` class, not
`RuntimeError`. Those extra assertions add no case.

## Tests to write

None. If you find a case the given tests miss, and coverage demands it, stop and report it
rather than editing a given file.

## Scope

| Path | Change |
| --- | --- |
| `src/docket/ids.py` | requirement 1: `new_event_id` |
| `src/docket/core.py` | requirements 2 to 6 |
| `tests/unit/test_event_ids.py` | delete the 1 marker line only; leave `MARK` |
| `tests/integration/test_calendar_core.py` | delete the 29 marker lines only; leave `MARK` |
| `docs/progress.md` | one `## Phase 7c:` entry |

No other file. In particular not `src/docket/store.py`, not `src/docket/calendar_plan.py`,
not `src/docket/domain.py`, not `src/docket/schema.py`, not `pyproject.toml`, not
`AGENTS.md`, not `docs/architecture.md`, not `docs/decisions.md`, not `docs/roadmap.md`,
not `docs/verification/probe-07a.py`, not `docs/verification/probe-07b.py`.

## Docs

A later docs agent applies these replacements. The 7c coder leaves the three files
untouched.

In `AGENTS.md`, replace the Time-and-ids bullet with exactly:

```markdown
- **Time and ids come from one place.** Read the current time only through `docket.clock.now()`, called through the module (`clock.now()`, not `from docket.clock import now`). Persistent internal rows use SQLite-assigned, never-reused row numbers: existing tasks `t1`, links `l1`, and future reminders `r1`. Outbound retry keys come only from `docket.ids.new_id()`, called through the module, and are persisted once and reused on retry. Calendar event ids come only from `docket.ids.new_event_id()`, called through the module, and are persisted once and reused on retry. Pure planners allocate no IDs. Tests can replace clock/ID functions.
```

In `docs/decisions.md`, replace item 1 of "Stage 7 Google Calendar writes (2026-12-29)"
with exactly:

```markdown
1. **Dependency.** `httpx2` moves from a dev dependency to a runtime dependency. It is declared in Phase 7d and no earlier (owner approved).
```

In `docs/architecture.md`, replace the planned-tables paragraph with exactly:

```markdown
Tables built in Phase 7a: `calendar_links` and `calendar_queue` (Stage 7: each event's kind, calendar, id and last written title and time; the writes waiting to be sent). Planned tables: `proposals` (Stage 10: source, title, optional deadline, evidence quote, confidence, state, the task it became). There are no `alerts` or `problems` tables: problems are derived on read (`docket.problems.find_problems`, over `loop_status` and the send queue), and Stage 7 adds the codes `calendar_queued`, `calendar_failing` and `google_token_expired` the same way. Reminders gain a held flag in Stage 9.
```

In `docs/architecture.md`, also replace the paragraph that starts `**Ids.**` with exactly:

```markdown
**Ids.** Internal rows use SQLite-assigned, never-reused row numbers shown with a letter: tasks `t1`, links `l1`, reminders `r1`. Outbound retry keys come from `docket.ids.new_id()`, are stored once with the post or digest they send, and are reused on every attempt. Calendar event ids come from `docket.ids.new_event_id()`, are stored once with the queued write that first needs them, are kept on the calendar link once written, and are reused on every attempt. Task ids fit the email service's rule (ASCII letters, digits, `-` and `_`).
```

Change no other line of those three files.

## Out of scope

- **The lost-edit window.** Re-queuing clears the claim and settle never checks it, so a
  settle of a claimed row could drop a newer edit. Nothing calls settle until 7f. 7f must
  close this. 7c does not.
- Any HTTP, any Google endpoint, any OAuth, any token, any `httpx` import. 7d brings
  sign-in and promotes `httpx2`.
- The Calendar client (7e), the `docket-calendar` thread, the backoff policy, the problem
  codes and the `docket status` line (7f).
- Calling `claim_calendar_writes`, `fail_calendar_write` or `settle_calendar_write` from
  core.
- Backfilling tasks that already exist, and any manual push command.
- Reading the calendar, reconciling, EventKit, Microsoft Graph (Stages 8 and 9).
- The popup alert field. Queued rows carry title and times only.
- Changing `docs/verification/probe-07a.py` or `docs/verification/probe-07b.py`.
- Editing `AGENTS.md`, `docs/architecture.md` or `docs/decisions.md`: the Docs section
  holds the replacements for a later docs agent.
- Editing `docs/roadmap.md`: that is done with this spec.

## Rules that bite

- **Event ids come from `ids.new_event_id`**, never from `ids.new_id`. Reminder tests
  replace `new_id` with a finite list.
- **One clock read per public write.** An extra `clock.now()` fails the existing
  `fixed_times` lists.
- **A failed queue rolls the task change back.** Catching the store error and keeping the
  task fails the given rollback test.
- **An unsent insert stays an insert.** Patching a kind that has no link would ask 7e to
  patch an event Google does not have.
- **An older task's start, done and cancel queue nothing.** Inserting on done of a
  pre-existing task fails the given older-task test.
- **`docket.core` is the only write path.** CLI, MCP and intake stay thin.
- **Do not reformat the given test files.** Delete the 30 marker lines, leave `MARK`,
  change nothing else.
- **100% of the new lines in `core.py`.** Every branch the requirements name has a given
  test.
- **Leave the three design docs alone.** Their replacements are in Docs, for a later
  agent.

## Acceptance

| Command | Must show |
| --- | --- |
| `.venv/bin/python -m pytest --no-cov -q` | at least `2485 passed`, 0 failed, 0 skipped, 0 xfailed |
| `.venv/bin/python scripts/check.py --first core` | last line `All checks passed.`; `tests (core): passed`; at least 2485 passed (N 2452 + 33 given cases), 0 failed, 0 skipped, 0 xfailed; no warnings summary; every line of the `Sections:` table shows 0 failed |
| `.venv/bin/python -m pytest tests/unit/test_event_ids.py tests/integration/test_calendar_core.py --no-cov -q` | `33 passed` |
| `.venv/bin/python -m coverage report --show-missing` | `TOTAL` at `100%`, 0 missing and 0 partial branches, with `src/docket/core.py` present and at 100% |
| `git diff HEAD --name-only -- src scripts tests` | exactly `src/docket/core.py`, `src/docket/ids.py`, `tests/unit/test_event_ids.py` and `tests/integration/test_calendar_core.py`; nothing else |
| `git status --porcelain -- src scripts tests` | the same paths |
| `git diff HEAD --numstat -- tests` | two rows: `0` insertions and `1` deletion for `tests/unit/test_event_ids.py`, and `0` insertions and `29` deletions for `tests/integration/test_calendar_core.py` |
| `.venv/bin/python docs/verification/probe-07c.py` | every line ends in `ok`, last line `FAILURES 0` |
| `.venv/bin/python docs/verification/probe-07b.py` | every line ends in `ok`, last line `FAILURES 0` |
| `.venv/bin/python docs/verification/probe-07a.py` | two `ok` lines, last line `FAILURES 0` |
| `.venv/bin/python -m ruff format --check .` | nothing to reformat |
| `.venv/bin/python scripts/check_reports.py --phase 7c` | `Reports OK.` |
| `.venv/bin/python -m pip list \| wc -l` | the same number as before the phase |
| `git diff HEAD --stat -- docs/verification/probe-07c.py docs/verification/probe-07b.py docs/verification/probe-07a.py` | no output |
| `git diff HEAD -- src/docket/store.py src/docket/calendar_plan.py src/docket/domain.py src/docket/schema.py pyproject.toml AGENTS.md docs/architecture.md docs/decisions.md` | no output |

Searches. Each must print nothing.

```zsh
git grep --untracked -n -F 'xfail' -- tests
git grep --untracked -n -E 'httpx|requests|urllib|http\.client' -- src
git grep --untracked -n -E 'queue_calendar_write|plan_events|plan_operations|new_event_id' -- src/docket/cli.py src/docket/writes.py src/docket/intake.py src/docket/mcp_server src/docket/web.py
git grep --untracked -n -E 'claim_calendar_writes|fail_calendar_write|settle_calendar_write' -- src/docket/core.py
git grep --untracked -n -i -E 'google|oauth|token' -- src/docket/core.py src/docket/ids.py
git grep --untracked -n -F 'ids.new_id' -- src/docket/core.py
git grep --untracked -n -F 'DOCKET_' -- src/docket/core.py src/docket/ids.py
git grep --untracked -n -F 'pragma: no cover' -- src
git grep --untracked -n -E 'Discord|discord' -- src
git grep --untracked -n -i conductor -- src
git grep --untracked -n -E 'datetime\.now|datetime\.utcnow|date\.today|time\.time\(|from docket\.(clock|ids) import' -- src ':!src/docket/clock.py'
git grep --untracked -n -E 'ollama|anthropic|openai|langchain' -- src
```

Search 1 is the marker rule: all 30 sites are gone. Search 2 is Stage 7's hard boundary,
that no outbound HTTP arrives before sign-in. Search 3 keeps the thin layers thin.
Search 4 keeps 7c from draining. Searches 5, 6 and 7 keep core and ids what they are: no
vendor, no secret, event ids not drawn from `new_id`, no setting. Searches 8, 9 and 10
are standing rules. Searches 11 and 12 are standing rules from earlier phases. Search 6
allows `ids.new_event_id`.

## Corrections

Made on 2026-12-29, before the package was committed and before any coder ran. The first
package check passed and left four notes, which the owner asked to have closed. The text
above already carries every change. No count moved: 30 given functions, 33 cases, 30
markers, Start at least `2452 passed, 33 xfailed`, finished floor 2485.

1. **The Start sentence.** It said every given test imports the new names inside its body.
   Only the unit test does. The integration file stubs `ids.new_event_id` with
   `raising=False`. The Goal and that file's docstring now say so.
2. **Reopening a linked done task, and a zone-only change.** No given test decided either.
   Four existing given tests gained a second step:
   `test_a_deadline_change_after_settle_queues_a_patch` and
   `test_a_work_time_change_after_settle_queues_a_patch` (zone alone),
   `test_done_after_settle_queues_a_patch_with_done_in_front` (reopen after the done patch
   settled) and `test_cancel_after_settle_queues_a_delete` (reopen while the delete of a
   linked event still waits). Requirement 3 now says that a zone alone is a difference.
   Requirement 4 did not say what a reopen queues for a kind that has a link; it now says
   a `patch`, which the architect's decision on never-written events already implied.
   The guide gained spot checks S33 to S36.
3. **The Ids paragraph of `docs/architecture.md`.** The Docs section now gives its exact
   replacement, under owner decision 2A. It is still for a later docs agent.
4. **The coverage row.** The spec asked for `src/docket/core.py` among the measured files
   and the guide's G4 for it present and at 100%. Both now use the guide's wording, which is
   also the wording of Phase 7b's guide.
5. **Guide G14, found in this pass.** It demanded an empty diff for the two given test
   files, which the coder must edit to delete the markers, so correct work would have
   failed. It now lists only the three probes, as this spec's row does. G7 still judges the
   test files.
6. **The roadmap, found in this pass.** Its status line said the 7c coder corrects
   `docs/decisions.md`. It now says a later docs agent does, as decision 2A has it.
