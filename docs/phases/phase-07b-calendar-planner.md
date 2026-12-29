# Phase 7b: The calendar planner

## Goal

The pure planner Stage 7 uses to say what events a task should have, and which operations close
the gap against what was last written. `docket.calendar_plan` turns a task into at most two
desired events (deadline first, then work) and compares those events with the last written
values. Nothing is queued, nothing is sent, and `docket.core` is not touched. Sign-in, the
Calendar client and the drain thread stay in later letters.

Sections: `core`.

Follow `docs/phase-conventions.md`. N is 2409, the total of Phase 7a's review
(`docs/reviews/phase-07a-calendar-queue.md:4`).

Start: `.venv/bin/python -m pytest --no-cov -q` shows at least `2409 passed, 43 xfailed` with no
`--ignore`. Every given test imports the new names inside its body, so the new file collects
cleanly today. The 43 are this phase's given cases, all marked. Confirm that line before you
change anything and say so in your progress entry.

## Facts

- **The reminder planner is the model.** `src/docket/reminder_plan.py:1-49` is a pure module: a
  `Plannable` Protocol, a frozen result record, and one function that reads only the object it is
  given. It allocates no id (`AGENTS.md`). 7b's planner follows that shape and adds a second
  function that compares desired events with last-written values.
- **The task's shape.** `Task` (`src/docket/store.py:63-75`) carries `title`, `state`, `deadline`
  and `work`. `Deadline` (`src/docket/deadlines.py:51-59`) is `at` (a UTC instant), `zone` (IANA)
  and `time_given`. `WorkTime` (`:62-76`) is `start`, `minutes` and `zone`, with `end` as
  `start + minutes`. States are `open`, `in_progress`, `done` and `cancelled`
  (`src/docket/domain.py:7-14`).
- **The stage's vocabulary already exists.** `CALENDAR_KINDS = ("deadline", "work")`,
  `CALENDAR_ACTIONS = ("insert", "patch", "delete")` and `DEADLINE_EVENT_MINUTES = 30` are at
  `src/docket/domain.py:68-70`. 7a put them there so this phase does not edit `domain.py`.
- **`calendar_links` stores last-written values under different time names.** `CalendarLink`
  (`src/docket/store.py:141-152`) has `kind`, `title`, `zone`, `day`, `start_at` and `end_at`.
  The planner's `Linked` Protocol uses `start` and `end`; mapping the store names is 7c's.
- **There is no public "local date of this instant" helper.** `deadlines.py` converts a wall time
  to UTC (`:38-48`) and does not go the other way. The planner computes
  `at.astimezone(ZoneInfo(zone)).date()` itself.
- **Worked instants, from the standard library.** `2026-11-20 17:00` in `America/New_York` is
  `2026-11-20 22:00Z`. `2026-11-21 02:00Z` is still `2026-11-20` in that zone.
  `2026-03-08 04:30Z` is `2026-03-07 23:30` in that zone, the evening before the 2026 spring
  change, so the local date is the 7th and the UTC date is the 8th. A 30-minute deadline event
  starting at `22:00Z` ends at `22:30Z`. A 90-minute work event starting at `14:00Z` ends at
  `15:30Z`. `2026-11-21 05:00Z` is `2026-11-21` in `America/New_York` and `2026-11-20` in
  `America/Chicago`.
- **Critical modules are listed in `scripts/critical_modules.txt`** and read by
  `scripts/check.py`. Every line and branch of each listed module must be covered. The file
  currently ends at `_store_calendar.py` (`:39`).
- **Nothing in `src/` names the planner today.** `calendar_plan`, `DesiredEvent`, `plan_events`,
  `plan_operations` and `DONE_PREFIX` appear in no production file. The given test file and
  `docs/verification/probe-07b.py` name them; that is this package, not a caller.

## Owner's decisions

- **2026-12-29, the first split.** Stage 7 became 7a to 7e, with no HTTP, no core change and no
  thread before the planner.
- **2026-12-29, the trim.** The owner moved the planner, its three requirements and its test file
  out of 7a. The first 7b then held the planner plus `core` queuing.
- **2026-12-29, this split.** The owner answered "use recommended": 7b is the planner only
  (`docket.calendar_plan` and its tests). 7c is `core` queuing. Sign-in, the Calendar client and
  the drain thread become 7d, 7e and 7f.
- **2026-12-29, what an event is.** A deadline with no time given is an all-day event on its date;
  a deadline with a time is a 30-minute timed event; a work time is a timed event of its own
  length. Each gets a popup alert at the event start, which is 7e's field to send.
- **2026-12-29, the title.** Written verbatim, with `Done: ` in front once the task is done.
- **2026-12-29, existing tasks**, recorded for 7c and later, not built here. Editing or reopening
  a task that existed before this ships (title, deadline or work time) adds its events. Starting,
  finishing or cancelling it adds nothing.
- **2026-12-29, queue from day one**, recorded for 7c and later, not built here. Queue from day
  one and send everything on the first drain, including events whose time has passed.
- **2026-12-29, no backfill**, no manual push command, and no new dependency in this phase.
- **2026-12-29, the privacy line.** Only the approved title and times reach the calendar, the
  work-time event included. Nothing else about a task is ever sent.

## Architect's decisions

- **7b stops at the planner.** Queuing, pending-row comparison, the delete-before-send rule and
  the audit rule belong to 7c. They are recorded here so 7c does not re-ask them:
  - Pending rows count, not just links.
  - Cancelling before an event was ever sent queues a delete; the Calendar client must treat not
    found as success.
  - Queuing adds no audit row.
- **`Linked` uses `start` and `end`.** Comparison is field for field with `DesiredEvent`. 7c maps
  `CalendarLink.start_at` and `end_at`.
- **`DesiredEvent` checks its own shape; `Operation` does not.** The given refusals construct
  events. An operation is a frozen record, like `PlannedReminder`.
- **A cancelled task wants no event. Every other state wants the events its deadline and work
  time describe.** `in_progress` is the same as `open`. `done` keeps the events and prefixes the
  title.
- **The all-day date is the deadline's local date in the deadline's own zone**, including on a
  daylight-saving change day. The timed deadline event lasts `domain.DEADLINE_EVENT_MINUTES`
  elapsed minutes from the stored UTC instant.
- **Comparison ignores event id, calendar id and written-at.** A patch is any difference in
  title, zone, day, start or end.
- **The planner imports `domain` and `deadlines` only.** It does not import `store` or `core`.
- **Markers stay the 7a form.** Each given function carries one strict `xfail` whose reason is
  `Phase 7b given test: remove this marker`. The coder deletes those marker lines and nothing
  else in the given file. The spent `MARK` constant stays, as it did after 7a.

## Requirements

1. **The module and its public names.** `src/docket/calendar_plan.py` exists and holds exactly
   these public names, in this style:

   ```python
   DONE_PREFIX = "Done: "
   KIND_MESSAGE = "invalid calendar kind"
   EVENT_MESSAGE = "invalid calendar event"

   class CalendarPlanError(ValueError):
       ...

   class Plannable(Protocol):
       @property
       def state(self) -> str: ...
       @property
       def title(self) -> str: ...
       @property
       def deadline(self) -> Deadline | None: ...
       @property
       def work(self) -> WorkTime | None: ...

   class Linked(Protocol):
       @property
       def kind(self) -> str: ...
       @property
       def title(self) -> str: ...
       @property
       def zone(self) -> str: ...
       @property
       def day(self) -> date | None: ...
       @property
       def start(self) -> datetime | None: ...
       @property
       def end(self) -> datetime | None: ...

   @dataclass(frozen=True)
   class DesiredEvent:
       kind: str
       title: str
       zone: str
       day: date | None
       start: datetime | None
       end: datetime | None

   @dataclass(frozen=True)
   class Operation:
       action: str
       kind: str
       event: DesiredEvent | None

   def plan_events(task: Plannable) -> tuple[DesiredEvent, ...]: ...
   def plan_operations(
       task: Plannable, links: Sequence[Linked]
   ) -> tuple[Operation, ...]: ...
   ```

   `CalendarPlanError` is a `ValueError`. Private helpers are allowed. The module imports
   `docket.domain` and `docket.deadlines` and does not import `docket.store` or `docket.core`.
2. **A desired event is either all-day or timed.** Constructing a `DesiredEvent` raises
   `CalendarPlanError(KIND_MESSAGE)` when `kind` is not in `domain.CALENDAR_KINDS`, and
   `CalendarPlanError(EVENT_MESSAGE)` unless exactly one of these holds:
   - `day` is a `date`, and `start` and `end` are both `None`;
   - `day` is `None`, `start` and `end` are both UTC datetimes (`tzinfo is UTC`), and `end` is
     after `start`.

   The UTC and ordering checks are **one** condition,
   `start.tzinfo is not UTC or end.tzinfo is not UTC or end <= start`, not three statements.
   A naive start, a naive end, a non-UTC start with a UTC end, a non-UTC aware pair, a UTC
   start with a non-UTC end, a missing start, a missing end, both a day and a pair of instants,
   neither a day nor a pair, and an empty or backwards span are all `EVENT_MESSAGE`. A valid
   event is frozen. `CalendarPlanError` is a `ValueError`.
3. **What a task's events are.** `plan_events` returns `()` when `task.state` is `cancelled`,
   and `()` when the task has neither a deadline nor a work time. Otherwise it returns the
   deadline event first when there is a deadline, then the work event when there is a work time.
   The title is `task.title` verbatim, or `DONE_PREFIX + task.title` when `task.state` is
   `done`. `open` and `in_progress` use the verbatim title.
   - A deadline with `time_given` false is an all-day event whose `day` is
     `deadline.at.astimezone(ZoneInfo(deadline.zone)).date()` and whose `zone` is
     `deadline.zone`.
   - A deadline with `time_given` true is a timed event from `deadline.at` lasting
     `domain.DEADLINE_EVENT_MINUTES` elapsed minutes, with `zone` `deadline.zone`.
   - A work time is a timed event from `work.start` to `work.end`, with `zone` `work.zone`.
4. **What has to change.** `plan_operations` returns at most one operation per kind, deadline
   first. For each kind in `domain.CALENDAR_KINDS`:
   - a desired event and no link of that kind is `insert`, carrying that event;
   - a link of that kind and no desired event is `delete`, with `event=None`;
   - both present and any of title, zone, day, start or end differing is `patch`, carrying the
     desired event;
   - both present and those five values equal is nothing.

   Comparison is by those values. Event id is never read. A link whose kind is not in
   `domain.CALENDAR_KINDS` is ignored. If two links share a kind, the last one in `links` is
   the one compared. Input order of `links` does not change the result order.
5. **Purity.** `plan_events` and `plan_operations` read no clock, no id source, no settings, no
   store and no file. They write nothing to stdout or stderr. Repeated calls with equal inputs
   return equal tuples. The inputs are not mutated.
6. **Tooling and coverage.** `scripts/critical_modules.txt` gains exactly one line,
   `calendar_plan.py`, so the new module is held to 100% line and branch coverage. No
   `# pragma: no cover`. No dependency is added, no setting is added, and `pyproject.toml` is
   not touched. `src/docket/core.py` is not touched. Nothing queues a calendar write.
7. **Given markers.** `tests/unit/test_calendar_plan.py` carries 20 strict `xfail` markers, one
   per function, each with the reason `Phase 7b given test: remove this marker`. Delete all 20
   once requirements 1 to 6 are done, and nothing else in that file. Leave the `MARK` constant.
   Then append the progress entry for `## Phase 7b: The calendar planner (YYYY-MM-DD)` at the
   end of `docs/progress.md`.

## Given files

Committed with this spec. Every given test is behind a strict `xfail` whose reason is
`Phase 7b given test: remove this marker`, and every one of those fails today.

| Path | What it is | Cases |
| --- | --- | --- |
| `tests/unit/test_calendar_plan.py` | new: the planner's given tests, including the sixteen functions named in Phase 7a's "Carried to 7b" | 43 |
| `docs/verification/probe-07b.py` | the verifier's probe | — |

Given test count: **43 cases** from **20 functions**. The twenty functions are
`test_a_task_with_no_deadline_and_no_work_wants_no_event`,
`test_a_deadline_with_no_time_given_is_an_all_day_event_on_its_local_date`,
`test_the_local_date_of_an_all_day_event_follows_the_deadlines_own_zone`,
`test_a_deadline_with_a_time_is_a_thirty_minute_timed_event`,
`test_a_work_time_is_a_timed_event_of_its_own_length`,
`test_a_task_with_both_wants_the_deadline_event_first`,
`test_a_done_task_keeps_its_events_with_done_in_front_of_the_title`,
`test_a_cancelled_task_wants_no_event_at_all`,
`test_an_event_is_either_all_day_or_timed_and_never_empty` (ids `neither`, `both`, `no-end`,
`empty`, `backwards`, `naive`, `offset`, `end-offset`, `end-naive`, `start-offset`,
`no-start`),
`test_an_event_of_an_unknown_kind_is_refused`,
`test_an_event_with_no_link_is_an_insert`,
`test_a_link_with_no_event_is_a_delete_and_carries_no_event`,
`test_nothing_is_planned_when_the_link_already_matches` (ids `deadline`, `timed`, `work`),
`test_a_link_that_differs_in_any_field_is_a_patch` (ids `title`, `zone`, `day`, `timed`),
`test_a_timed_link_that_differs_in_start_or_end_is_a_patch` (ids `start`, `end`),
`test_a_work_link_that_differs_is_a_patch` (ids `title`, `zone`, `start`, `end`),
`test_the_operations_come_deadline_first_and_one_per_kind`,
`test_each_event_keeps_the_zone_it_was_given` (ids `deadline`, `work`, `chicago-date`,
`chicago-timed`),
`test_when_two_links_share_a_kind_the_last_one_is_compared` (ids `last-matches`,
`last-differs`) and `test_planning_reads_no_clock_no_ids_and_no_store`.

The local-date test also plans `2026-03-08 04:30Z` in `America/New_York` and expects the local
date `2026-03-07`. The both-events test also plans the same task as `in_progress` and expects
the same two events. The matching-link test also passes a link whose kind is `reminder` and
expects no operation. The first test also asserts `issubclass(CalendarPlanError, ValueError)`.
The done-task test also plans operations against an unprefixed matching link and expects a
`patch` whose title carries `Done: `. The delete test also plans an open deadline-only task
against a leftover work link and expects a deadline `insert` and a work `delete`. The purity
test also patches `builtins.open`. Those extra assertions add no case.

## Tests to write

None. If you find a case the given tests miss, and coverage demands it, stop and report it
rather than editing a given file.

## Scope

| Path | Change |
| --- | --- |
| `src/docket/calendar_plan.py` | new: requirements 1 to 5 |
| `scripts/critical_modules.txt` | requirement 6: one line |
| `tests/unit/test_calendar_plan.py` | delete the 20 marker lines only; leave `MARK` |
| `docs/progress.md` | one `## Phase 7b:` entry |

No other file. In particular not `src/docket/core.py`, not `src/docket/store.py`, not
`src/docket/domain.py`, not `pyproject.toml`, not `docs/` other than the progress entry.

## Out of scope

- **`docket.core` queuing anything.** That is 7c, including pending rows counting, a delete
  queued when cancelling before the first send, and queuing adding no audit row.
- Any HTTP, any Google endpoint, any OAuth, any token, any `httpx` import. 7d brings sign-in.
- The Calendar client (7e), the `docket-calendar` thread, the backoff policy, the problem codes
  and the `docket status` line (7f).
- Mapping `CalendarLink.start_at` and `end_at` onto `Linked.start` and `end` (7c).
- Reading the calendar, reconciling, EventKit, Microsoft Graph (Stages 8 and 9).
- Backfilling tasks that already exist, and any manual push command.
- Editing `docs/architecture.md`, `docs/decisions.md` or `docs/roadmap.md`: those are the
  owner's, or already done with this spec.
- The popup alert field. The planner names title and times only.

## Rules that bite

- **The planner allocates no id** and reads no clock. `AGENTS.md` forbids both.
- **The all-day date comes from the deadline's zone**, never from the UTC date of the instant
  and never from the machine's zone.
- **A done task keeps its events.** Returning `()` for every ended state fails the done test.
- **A matching link yields no operation.** A patch on equal values would rewrite the calendar
  on every later drain.
- **100% of the new module.** Every refusal branch has a given test; if you add a branch the
  tests do not reach, coverage fails the phase.
- **Do not reformat the given test file.** Delete the 20 marker lines, leave `MARK`, change
  nothing else.
- **`docket.core` stays untouched.** Calling the planner from a task change is 7c.

## Acceptance

| Command | Must show |
| --- | --- |
| `.venv/bin/python -m pytest --no-cov -q` | at least `2452 passed`, 0 failed, 0 skipped, 0 xfailed |
| `.venv/bin/python scripts/check.py --first core` | last line `All checks passed.`; `tests (core): passed`; at least 2452 passed (N 2409 + 43 given cases), 0 failed, 0 skipped, 0 xfailed; no warnings summary; every line of the `Sections:` table shows 0 failed |
| `.venv/bin/python -m pytest tests/unit/test_calendar_plan.py --no-cov -q` | `43 passed` |
| `.venv/bin/python -m coverage report --show-missing` | `TOTAL` at `100%`, 0 missing and 0 partial branches, with `src/docket/calendar_plan.py` among the measured files |
| `git diff HEAD --name-only -- src scripts tests` | exactly `scripts/critical_modules.txt` and `tests/unit/test_calendar_plan.py`; nothing else. `src/docket/calendar_plan.py` is new and does not appear here |
| `git status --porcelain -- src scripts tests` | the same paths, plus exactly one untracked line, `?? src/docket/calendar_plan.py` |
| `git diff HEAD --numstat -- tests` | one row: `0` insertions and `20` deletions for `tests/unit/test_calendar_plan.py` |
| `.venv/bin/python docs/verification/probe-07b.py` | every line ends in `ok`, last line `FAILURES 0` |
| `.venv/bin/python docs/verification/probe-07a.py` | two `ok` lines, last line `FAILURES 0` |
| `.venv/bin/python -m ruff format --check .` | nothing to reformat |
| `.venv/bin/python scripts/check_reports.py --phase 7b` | `Reports OK.` |
| `.venv/bin/python -m pip list \| wc -l` | the same number as before the phase |
| `git diff HEAD --stat -- docs/verification/probe-07b.py docs/verification/probe-07a.py` | no output |

Searches. Each must print nothing.

```zsh
git grep --untracked -n -F 'xfail' -- tests
git grep --untracked -n -E 'httpx|requests|urllib|http\.client' -- src
git grep --untracked -n -E 'calendar_plan|plan_events|plan_operations' -- src ':!src/docket/calendar_plan.py'
git grep --untracked -n -E 'queue_calendar_write|calendar_queue|calendar_links' -- src/docket/core.py src/docket/calendar_plan.py
git grep --untracked -n -i -E 'google|oauth|token' -- src/docket/calendar_plan.py
git grep --untracked -n -E 'clock\.now|ids\.new_id|get_settings|from docket\.(store|core|clock|ids|config)' -- src/docket/calendar_plan.py
git grep --untracked -n -F 'DOCKET_' -- src/docket/calendar_plan.py
git grep --untracked -n -F 'pragma: no cover' -- src
git grep --untracked -n -E 'Discord|discord' -- src
git grep --untracked -n -i conductor -- src
git grep --untracked -n -E 'datetime\.now|datetime\.utcnow|date\.today|time\.time\(|from docket\.(clock|ids) import' -- src ':!src/docket/clock.py'
git grep --untracked -n -E 'ollama|anthropic|openai|langchain' -- src
```

Search 1 is the marker rule: all 20 sites are gone. Search 2 is Stage 7's hard boundary, that
no outbound HTTP arrives before sign-in. Search 3 keeps the planner from being called: 7c is
the first caller. Search 4 keeps this phase from queuing. Searches 5, 6 and 7 keep the new
module what it is: no vendor, no secret, no clock, no id, no store, no setting. Searches 8, 9
and 10 are standing rules. Searches 11 and 12 are standing rules from earlier phases. Search 6
allows `ZoneInfo` and `astimezone`: the all-day date needs both.
