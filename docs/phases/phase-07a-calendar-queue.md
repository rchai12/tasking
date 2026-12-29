# Phase 7a: The calendar queue

## Goal

The place Stage 7 keeps its work, and nothing that can reach Google. Migration 9 adds two tables:
`calendar_queue`, which holds one row per desired event and is emptied as each one is written, and
`calendar_links`, which remembers what was last written so that the next phase can tell there is
nothing to do. Six store methods queue, read, claim, fail and settle those rows, and the stage's
shared vocabulary (the two event kinds, the three actions, the event-id rule) lands in
`docket.domain`. No planner, no HTTP client, no OAuth, no setting, no thread, no change to
`docket.core`, and no dependency. The pure planner `docket.calendar_plan` is 7b's, by the owner's
decision of 2026-12-29; see "Carried to 7b" below.

Sections: `core`.

Follow `docs/phase-conventions.md`. N is 2364, the total of Phase 4e's review
(`docs/reviews/phase-04e-hermes-wording.md:4`).

Start: `.venv/bin/python -m pytest --no-cov -q` shows at least `2345 passed, 55 xfailed` with no
`--ignore`. Every given test imports the new names inside its body, so the new file collects
cleanly today. The 55 are 36 new given tests and 19 re-pinned cases that move the schema version
from 8 to 9; 2364 minus those 19 is 2345, and 2364 plus the 36 new ones is the 2400 the finished
phase must reach. Confirm that line before you change anything and say so in your progress entry.

## Facts

- **Migrations are append-only strings.** `src/docket/schema.py:271-281` holds
  `MIGRATIONS: tuple[str, ...]` and `SCHEMA_VERSION = len(MIGRATIONS)`, so appending `MIGRATION_9`
  is the whole mechanism; `_store_migrate.migrate` (`src/docket/_store_migrate.py:11-33`) applies
  `MIGRATIONS[version]` inside a transaction and then sets `PRAGMA user_version = version + 1`.
  Nothing in `_store_migrate.py` needs editing, because migration 9 backfills nothing.
- **A migration string is split by `store._statements`** (`src/docket/store.py:169-177`), which cuts
  on `sqlite3.complete_statement`, so several `CREATE TABLE` statements in one string are fine.
- **Row ids are rendered by hand.** `_ROW_ID = re.compile(r"[tlrpd]([1-9][0-9]*)")`
  (`src/docket/store.py:43`) and `_row_number` (`:200-204`) parse them; `f"t{...}"`, `f"l{...}"`,
  `f"r{...}"`, `f"p{...}"` and `f"d{...}"` render them. A sixth letter means editing that regex.
- **The post queue is the pattern to copy.** `queue_post` (`store.py:681-732`) validates, writes and
  returns a frozen dataclass; `claim_posts` (`:734-743`) takes `at` and `stale_before`;
  `release_post` (`:745-748`) clears the claim with `WHERE ... AND claimed_at = ?`. Every write
  calls `self._require_write(at)` first (`:593-597`), which raises `StoreError(TRANSACTION_MESSAGE)`
  outside a transaction. Stored instants go through `_instant` (`:180-181`) and come back through
  `_utc` (`:207-216`), which raises `StoreError(f"invalid stored {label}: {identifier}")`.
- **One table's SQL per `_store_*.py` module**, taking a `sqlite3.Connection` and primitives, with
  no validation; `store.py` owns validation, id parsing and dataclasses. `_store_posts.py` holds
  two sibling tables, so one module may hold `calendar_queue` and `calendar_links`.
- **The task's shape**, which the columns have to hold. `Task` (`store.py:57-69`) carries `title`,
  `state`, `deadline`, `work`. `Deadline` (`deadlines.py:51-59`) is `at` (a UTC instant), `zone`
  (IANA) and `time_given`, which is False when the 17:00 default was used. `WorkTime` (`:62-76`) is
  `start`, `minutes`, `zone`. That is why a queue row carries either a `day` or a pair of instants.
- **`ids.new_id()` needs no encoding.** It returns `uuid.uuid4().hex` (`src/docket/ids.py:4-5`), 32
  lowercase hex characters, and Google's event-id alphabet is base32hex (`0-9`, `a-v`), of which hex
  is a strict subset. The owner's "encoded into Google's allowed alphabet" is therefore a no-op, and
  this phase only has to refuse anything outside that alphabet.
- **Nothing in `src/` prefixes a title today**: `"Done: "` appears nowhere, and `TITLE_MAX = 100`
  (`domain.py:41`) bounds the stored title, not an event's.
- **Critical modules are listed in `scripts/critical_modules.txt`** (35 paths) and read by
  `scripts/check.py:199-209`; every line and branch of each must be covered.

## Owner's decisions

- **2026-12-29, the split.** Stage 7 becomes 7a to 7e, with no HTTP, no core change and no thread
  before 7b.
- **2026-12-29, the trim.** 7a as first specified carried the pure planner as well and came out
  about 1.3 times the size band. The owner moved the planner, its three requirements and its test
  file to 7b: 7a is now the migration and the store methods, and 7b is the planner plus `core`
  queuing a write on every approved change. Everything moved is listed under "Carried to 7b".
- **2026-12-29, the queue.** One row per desired event, superseded in place, its state derived from
  timestamps plus `next_try_at`, with an attempt count and exponential backoff (the backoff policy
  itself is 7e's).
- **2026-12-29, event identity.** The app generates the event id before the first attempt and stores
  it, so a retry updates an event instead of making a second one.
- **2026-12-29, what an event is.** A deadline with no time given is an all-day event on its date; a
  deadline with a time is a 30-minute timed event; a work time is a timed event of its own length.
  Each gets a popup alert at the event start, which is 7d's field to send.
- **2026-12-29, the title.** Written verbatim, with `Done: ` in front once the task is done. A title
  edit queues a write (7b).
- **2026-12-29, no backfill**, no manual push command, and no new dependency before 7c.
- **2026-12-29, the privacy line.** `docs/architecture.md:325` says "only the approved title and the
  deadline reach the Tasks calendar", which predates the work-time event. The architect's resolution,
  recorded here and left for the owner to apply to that document: **only the approved title and
  times reach the calendar, the work-time event included, exactly as rule 5 of `AGENTS.md` allows**.
  Nothing else about a task is ever sent: no source, no email reference, no audit, no state name.

## Architect's decisions

- **A settled row is deleted, not flagged.** `calendar_queue` holds only outstanding work, which is
  what `docs/architecture.md:81` promises ("the writes waiting to be sent"), and it keeps
  `UNIQUE (task, kind)` free for the next desired state. What was written lives in `calendar_links`.
- **The event id is sticky.** Once a `(task, kind)` row exists, superseding it keeps the stored
  `event_id` and ignores the argument, so a patch or a delete always targets the event an insert
  created. A fresh row takes the argument.
- **`queued_at` is not reset by superseding.** Nothing has been written yet, so the age of the
  pending work is still the age of the first queueing; 7e's "calendar queue is stuck" problem
  depends on that.
- **Exactly one of `day` and (`start_at`, `end_at`), enforced by the tables themselves.** An all-day
  event is a date with no instants; a timed event is two UTC instants with no date. Putting that
  invariant in a `CHECK` means no later phase can write a half-shaped row, whatever its own bugs.
- **The store allocates no id of its own.** The caller passes `ids.new_id()` in as the event id,
  exactly as `queue_post(key=ids.new_id())` does, which is what lets 7b plan without allocating.
- **`domain.DEADLINE_EVENT_MINUTES` lands here although 7a has no user for it.** It is one line, the
  given test `test_the_names` pins it, and keeping the stage's vocabulary in one place spares 7b a
  second edit to `domain.py`. A constant is covered by its import, so this costs no coverage.
- **Markers are inline this time.** The re-pins are one line each in ten files, so each carries the
  reason text inline rather than a per-file `MARK_7A` constant. The one exception is
  `tests/integration/test_store_safety_coverage.py`, where the marker lives inside a
  `pytest.param(...)` and needs the constant to fit the line.
- **Only one parametrized case is marked there.** `test_reference_rebuild_rechecks_the_version_before_its_sql`
  runs with `planted` 3 and 99, and only the `3` case asserts the schema version; marking the whole
  function would make the `99` case XPASS and fail under `strict=True`.
- **The phase was trimmed to fit the band.** As first specified it carried 12 requirements, about
  390 implementation lines and 59 new given tests, roughly 1.3 times the limit in
  `docs/phase-conventions.md`. The owner moved the planner to 7b on 2026-12-29, which is the
  version you are reading: nine requirements, about 250 implementation lines and 36 new given
  tests.

## Carried to 7b

The owner's decision of 2026-12-29. None of this is yours to build; it is listed so that 7b's spec
can pick it up without re-deriving it, and so that a verifier who read the first version of this
spec knows where it went.

- **The module `src/docket/calendar_plan.py`**: `DONE_PREFIX = "Done: "`, `CalendarPlanError`, the
  frozen `DesiredEvent` (`kind`, `title`, `zone`, `day`, `start`, `end`) and `Operation` (`action`,
  `kind`, `event`), the `Plannable` and `Linked` Protocols, and the functions
  `plan_events(task) -> tuple[DesiredEvent, ...]` and
  `plan_operations(task, links) -> tuple[Operation, ...]`.
- **The three requirements that described it**, formerly 9, 10 and 11: the module and its public
  names; what a task's events are (deadline first, then work; `()` for a cancelled task or one with
  neither; the title verbatim with `Done: ` in front once done; a deadline with no time given an
  all-day event on its date **in the deadline's own zone**; one with a time a timed event lasting
  `domain.DEADLINE_EVENT_MINUTES`; a work time a timed event of `work.minutes`); and what has to
  change (at most one operation per kind, deadline first: `insert`, `patch` on any difference in
  title, zone, day, start or end, nothing when they match, `delete` with `event=None` when a link
  has no desired event, compared by value and never by event id).
- **The facts 7b will want**, already established: `src/docket/reminder_plan.py:1-49` is the model
  for a pure planner; `deadlines.py` has no public "local date of this instant" helper, so the
  planner computes `at.astimezone(ZoneInfo(zone)).date()` itself; `AGENTS.md` forbids a planner to
  allocate an id; and `docs/architecture.md:81` promised `calendar_links` would hold "the last
  written title and time", which is what makes a by-value comparison possible.
- **The sixteen test functions of `tests/unit/test_calendar_plan.py`**, written during 7a and then
  set aside: `test_a_task_with_no_deadline_and_no_work_wants_no_event`,
  `test_a_deadline_with_no_time_given_is_an_all_day_event_on_its_local_date`,
  `test_the_local_date_of_an_all_day_event_follows_the_deadlines_own_zone`,
  `test_a_deadline_with_a_time_is_a_thirty_minute_timed_event`,
  `test_a_work_time_is_a_timed_event_of_its_own_length`,
  `test_a_task_with_both_wants_the_deadline_event_first`,
  `test_a_done_task_keeps_its_events_with_done_in_front_of_the_title`,
  `test_a_cancelled_task_wants_no_event_at_all`,
  `test_an_event_is_either_all_day_or_timed_and_never_empty` (ids `neither`, `both`, `no-end`,
  `empty`, `naive`), `test_an_event_of_an_unknown_kind_is_refused`,
  `test_an_event_with_no_link_is_an_insert`,
  `test_a_link_with_no_event_is_a_delete_and_carries_no_event`,
  `test_nothing_is_planned_when_the_link_already_matches`,
  `test_a_link_that_differs_in_any_field_is_a_patch` (ids `title`, `zone`, `day`, `timed`),
  `test_the_operations_come_deadline_first_and_one_per_kind` and
  `test_planning_reads_no_clock_no_ids_and_no_store`. That is 23 cases, with fake `Plannable` and
  `Linked` dataclasses, a deadline at `2026-11-20 17:00` New York (`22:00Z`), a second instant at
  `2026-11-21 02:00Z` that is still the 20th in New York, and a work time at `14:00Z` for 90
  minutes.
- **The spot checks that went with it**: the all-day date taken from UTC instead of the zone, a
  dropped `Done: ` prefix, a 60-minute deadline event, a matching link still yielding a `patch`,
  the work event planned before the deadline event, and a `DesiredEvent` that validates nothing.
- **One line of the tooling requirement**: `calendar_plan.py` joins
  `scripts/critical_modules.txt` in 7b. 7a adds only `_store_calendar.py`.

## Requirements

1. **Migration 9.** `src/docket/schema.py` gains `MIGRATION_9`, appended to `MIGRATIONS` so that
   `SCHEMA_VERSION` is 9, creating exactly these two tables and nothing else. Migrations 1 to 8 are
   not touched.

   ```sql
   CREATE TABLE calendar_queue (
       number INTEGER PRIMARY KEY AUTOINCREMENT,
       task INTEGER NOT NULL REFERENCES tasks(number),
       kind TEXT NOT NULL CHECK (kind IN ('deadline', 'work')),
       action TEXT NOT NULL CHECK (action IN ('insert', 'patch', 'delete')),
       event_id TEXT NOT NULL CHECK (length(event_id) BETWEEN 5 AND 1024),
       title TEXT,
       zone TEXT,
       day TEXT CHECK (day IS NULL OR date(day) IS day),
       start_at TEXT,
       end_at TEXT,
       attempts INTEGER NOT NULL DEFAULT 0 CHECK (attempts >= 0),
       queued_at TEXT NOT NULL,
       next_try_at TEXT NOT NULL,
       claimed_at TEXT,
       UNIQUE (task, kind),
       CHECK ((action = 'delete') = (title IS NULL)),
       CHECK ((action = 'delete') = (zone IS NULL)),
       CHECK (action = 'delete' OR (day IS NULL) <> (start_at IS NULL)),
       CHECK ((start_at IS NULL) = (end_at IS NULL))
   ) STRICT;
   CREATE TABLE calendar_links (
       task INTEGER NOT NULL REFERENCES tasks(number),
       kind TEXT NOT NULL CHECK (kind IN ('deadline', 'work')),
       event_id TEXT NOT NULL UNIQUE CHECK (length(event_id) BETWEEN 5 AND 1024),
       calendar_id TEXT NOT NULL CHECK (length(calendar_id) BETWEEN 1 AND 1024),
       title TEXT NOT NULL,
       zone TEXT NOT NULL,
       day TEXT CHECK (day IS NULL OR date(day) IS day),
       start_at TEXT,
       end_at TEXT,
       written_at TEXT NOT NULL,
       PRIMARY KEY (task, kind),
       CHECK ((day IS NULL) <> (start_at IS NULL)),
       CHECK ((start_at IS NULL) = (end_at IS NULL))
   ) STRICT;
   ```

   The column order is part of the requirement:
   `tests/integration/test_calendar_queue.py::test_the_two_calendar_tables_hold_their_columns`
   reads `PRAGMA table_info` for both and compares the names in order.
2. **A sixth row-id letter.** `_ROW_ID` in `src/docket/store.py:43` becomes
   `re.compile(r"[tlrpdc]([1-9][0-9]*)")`, and a `calendar_queue` row is rendered `f"c{number}"`.
   `calendar_links` rows have no id: they are addressed by task and kind.
3. **New names in `docket.domain`**, at the end of the file, in its existing style:
   `CALENDAR_KINDS = ("deadline", "work")`, `CALENDAR_ACTIONS = ("insert", "patch", "delete")`,
   `DEADLINE_EVENT_MINUTES = 30`, and `valid_event_id(value: object) -> bool`, true for a `str` of 5
   to 1024 characters whose every character is in Google's base32hex alphabet, the digits `0` to `9`
   and the lowercase letters `a` to `v`. It is written in the style of `valid_request_key`
   (`domain.py:49-50`).
4. **New message constants in `src/docket/store.py`**, beside the existing block at `:33-41`, with
   exactly this text: `CALENDAR_KIND_MESSAGE = "invalid calendar kind"`,
   `CALENDAR_ACTION_MESSAGE = "invalid calendar action"`, `EVENT_ID_MESSAGE = "invalid event id"`,
   `CALENDAR_WRITE_MESSAGE = "invalid calendar write"`,
   `UNKNOWN_CALENDAR_WRITE_MESSAGE = "unknown calendar write"`. A stored instant that cannot be read
   back raises the existing `_utc` message with the label `calendar time`, so the text is
   `invalid stored calendar time: c1`.
5. **Two frozen dataclasses in `src/docket/store.py`**, beside `Post`:

   ```python
   @dataclass(frozen=True)
   class CalendarWrite:
       id: str
       task_id: str
       kind: str
       action: str
       event_id: str
       title: str | None
       zone: str | None
       day: date | None
       start_at: datetime | None
       end_at: datetime | None
       attempts: int
       queued_at: datetime
       next_try_at: datetime
       claimed_at: datetime | None


   @dataclass(frozen=True)
   class CalendarLink:
       task_id: str
       kind: str
       event_id: str
       calendar_id: str
       title: str
       zone: str
       day: date | None
       start_at: datetime | None
       end_at: datetime | None
       written_at: datetime
   ```
6. **Queueing, superseded in place.**

   ```python
   def queue_calendar_write(
       self,
       task_id: str,
       *,
       kind: str,
       action: str,
       event_id: str,
       title: str | None,
       zone: str | None,
       day: date | None,
       start_at: datetime | None,
       end_at: datetime | None,
       at: datetime,
   ) -> CalendarWrite: ...
   ```

   In order: `_require_write(at)`; `_require_task(task_id)`; `kind` in `domain.CALENDAR_KINDS` else
   `StoreError(CALENDAR_KIND_MESSAGE)`; `action` in `domain.CALENDAR_ACTIONS` else
   `StoreError(CALENDAR_ACTION_MESSAGE)`; `domain.valid_event_id(event_id)` else
   `StoreError(EVENT_ID_MESSAGE)`; then the shape, which raises
   `StoreError(CALENDAR_WRITE_MESSAGE)` unless either the action is `delete` and `title`, `zone`,
   `day`, `start_at` and `end_at` are all None, or the action is not `delete` and `title` and `zone`
   are non-empty strings and exactly one of `day` and the pair (`start_at`, `end_at`) is given, both
   instants being UTC with `end_at` after `start_at`. That test lives in the module-level helper
   `_calendar_shape_ok(action, title, zone, day, start_at, end_at) -> bool`, and its UTC and
   ordering conditions are **one** condition,
   `start_at.tzinfo is not UTC or end_at.tzinfo is not UTC or end_at <= start_at`, not three
   statements (Corrections item 1). On success the row for `(task, kind)` is
   inserted, or updated in place keeping its `number`, its `event_id` and its `queued_at` and
   setting `attempts = 0`, `next_try_at = at` and `claimed_at = NULL`. The stored row is returned.
7. **Reading and claiming.**

   ```python
   def calendar_writes(self, task_id: str | None = None) -> list[CalendarWrite]: ...
   def calendar_links(self, task_id: str) -> list[CalendarLink]: ...
   def claim_calendar_writes(
       self, *, at: datetime, stale_before: datetime
   ) -> list[CalendarWrite]: ...
   ```

   `calendar_writes` returns every row, or one task's rows, ordered by `number`, and
   `calendar_links` one task's links ordered by `kind`; an unknown or malformed task id gives `[]`
   for both, as `reminders` does, and it does so through `_row_number` returning None into
   `WHERE task = ?`, with no Python branch of its own (Corrections item 1).
   `claim_calendar_writes` requires a transaction
   and a UTC `stale_before`, and claims every row whose `next_try_at <= at` and which is either
   unclaimed or whose `claimed_at < stale_before`, setting `claimed_at = at` and returning the
   claimed rows in `number` order.
8. **Failing and settling.**

   ```python
   def fail_calendar_write(
       self, write_id: str, *, claimed_at: datetime | None, next_try_at: datetime
   ) -> None: ...
   def settle_calendar_write(self, write_id: str, *, calendar_id: str, at: datetime) -> None: ...
   ```

   Both call `_require_write` (on `next_try_at` and on `at`) and then resolve the row through a
   `c`-prefixed id, raising `StoreError(UNKNOWN_CALENDAR_WRITE_MESSAGE)` for an unknown or
   malformed one. `fail_calendar_write` matches the claim with `claimed_at IS ?`, so `None` matches
   an unclaimed row, and sets `claimed_at = NULL`, `attempts = attempts + 1` and the new
   `next_try_at`. `settle_calendar_write` deletes the queue row and, in the same transaction, writes
   `calendar_links` for that task and kind: an `insert` or `patch` stores the row's event id,
   `calendar_id`, title, zone and times with `written_at = at`, replacing any earlier link; a
   `delete` removes the link if there is one.
9. **Tooling and coverage.** `scripts/critical_modules.txt` gains exactly one line,
   `_store_calendar.py`, so it is held to 100% line and branch coverage, and the new lines in
   `store.py`, `schema.py` and `domain.py` are held to it as they already are. No
   `# pragma: no cover`. No dependency is added, no setting is added, and `pyproject.toml` is not
   touched. **`src/docket/calendar_plan.py` must not appear**: building it here is building 7b.

## Given files

Committed with this spec. Every test below **except Corrections item 2's three** is behind a strict
`xfail` whose reason is `Phase 7a given test: remove this marker`, and every one of those fails
today. Corrections item 2's tests were added after the code existed, so they carry no marker; read
that item before you touch them.

| Path | What it is | Cases |
| --- | --- | --- |
| `tests/integration/test_calendar_queue.py` | new: the migration's columns, the six store methods, superseding, claiming, failing, settling, every refusal, and (unmarked, Corrections item 2) the two reads of a task that is not there, a claim that does not match, and the tables' own rules | 45 |
| `tests/integration/test_store.py` | re-pin: `SCHEMA_VERSION == 9` and `user_version` 9 | 2 |
| `tests/integration/test_store_migrate.py` | re-pin: two `user_version(path) == 9` | 2 |
| `tests/integration/test_store_links.py` | re-pin: `len(MIGRATIONS) == 9` and a version-1 upgrade reaching 9 | 2 |
| `tests/integration/test_prune_store.py` | re-pin: `SCHEMA_VERSION` and `len(MIGRATIONS)` both 9 | 1 |
| `tests/integration/test_store_coordination.py` | re-pin: the three result tuples, and two more `(8, 1)` rows in the observed migration list | 5 |
| `tests/integration/test_store_safety_coverage.py` | re-pin: the `planted == 3` case alone, marked inside `pytest.param`, with a `MARK_7A` constant | 1 |
| `tests/integration/test_server.py` | re-pin: the app's store migrates to 9 | 1 |
| `tests/integration/test_reminder_storage_edges.py` | re-pin: a legacy plan upgrade reaching 9 | 1 |
| `tests/integration/test_audit_link_key_contracts.py` | re-pin: a legacy reference upgrade reaching 9 | 1 |
| `tests/integration/test_reference_migration.py` | re-pin: a new and a populated version-2 database both reaching 9 | 2 |
| `tests/integration/test_reference_coverage.py` | re-pin: a version-1 database keeping its rows through every migration | 1 |

Given test count: **64 cases** (45 new, 19 re-pinned), of which **55 are in 32 marked sites** and
nine are Corrections item 2's unmarked cases. The two populated-database
upgrades that earlier migration phases carried are `test_reference_migration.py`'s `populated-v2`
case and `test_reference_coverage.py`'s version-1 case; both are re-pinned rather than rewritten, so
migration 9 is proved to carry real rows forward.

## Tests to write

None. If you find a case the given tests miss, and coverage demands it, stop and report it rather
than editing a given file. That is what happened on 2026-12-28, and the answer was Corrections
item 2: the architect wrote the missing cases, you do not.

## Scope

| Path | Change |
| --- | --- |
| `src/docket/schema.py` | requirement 1: `MIGRATION_9` and its entry in `MIGRATIONS` |
| `src/docket/domain.py` | requirement 3 |
| `src/docket/store.py` | requirements 2, 4, 5, 6, 7, 8 |
| `src/docket/_store_calendar.py` | new: the SQL for both tables, in the `_store_posts.py` style, taking a connection and primitives and doing no validation |
| `scripts/critical_modules.txt` | requirement 9: one line |
| the 12 given test files | delete the markers only (see Acceptance). Corrections item 2's nine unmarked cases in `tests/integration/test_calendar_queue.py` are the architect's: leave them exactly as they are |
| `docs/progress.md` | one `## Phase 7a:` entry |

No other file. In particular not `pyproject.toml`, not `src/docket/core.py`, not `docs/`.

## Out of scope

- **The planner.** `src/docket/calendar_plan.py`, everything listed under "Carried to 7b", and
  `tests/unit/test_calendar_plan.py` all belong to 7b. Nothing in 7a computes what an event should
  be: the store takes the title, zone, day and instants it is given and checks their shape only.
- Any HTTP, any Google endpoint, any OAuth, any token, any `httpx` import. 7c brings the first one.
- `docket.core` queuing anything (7b), the `docket-calendar` thread, the backoff policy itself, the
  problem codes and the `docket status` line (7e).
- Reading the calendar, reconciling, EventKit, Microsoft Graph (Stages 8 and 9).
- Backfilling tasks that already exist, and any manual push command.
- Editing `docs/architecture.md:81` and `:325`, or `docs/decisions.md`: those are the owner's.

## Rules that bite

- **Shipped migrations are never edited** (`schema.py:3-4`). Append `MIGRATION_9`; leave 1 to 8 byte
  for byte as they are, or `test_reference_coverage.py`'s version-1 upgrade will tell you.
- **`claimed_at IS ?`, not `claimed_at = ?`.** `fail_calendar_write` must match an unclaimed row
  when `claimed_at` is None, and `= NULL` never matches anything in SQL.
- **`_require_write` comes first in every writer**, before the id is parsed, so that calling one
  outside a transaction says `a write needs a transaction` rather than `unknown calendar write`.
  The given test `test_every_calendar_write_needs_a_transaction` fails if you check in the other
  order.
- **No timezone arithmetic lives here.** The store writes the `day` it is handed and never works
  one out from an instant; that rule is 7b's, with its own tests.
- **100% of the new module.** Every refusal branch has a given test; if you add a branch the tests
  do not reach, coverage fails the phase.
- **Do not reformat the files you re-pin.** Delete the marker lines, change nothing else.

## Acceptance

| Command | Must show |
| --- | --- |
| `.venv/bin/python -m pytest --no-cov -q` | at least `2409 passed`, 0 failed, 0 skipped, 0 xfailed |
| `.venv/bin/python scripts/check.py --first core` | last line `All checks passed.`; `tests (core): passed`; at least 2409 passed (N 2364 + 45 new given cases), 0 failed, 0 skipped, 0 xfailed; no warnings summary; every line of the `Sections:` table shows 0 failed |
| `.venv/bin/python -m pytest tests/integration/test_calendar_queue.py --no-cov -q` | `45 passed` |
| `.venv/bin/python -c "from docket import schema; print(len(schema.MIGRATIONS), schema.SCHEMA_VERSION)"` | `9 9` |
| `.venv/bin/python -m coverage report --show-missing` | `TOTAL` at `100%`, 0 missing and 0 partial branches, with `src/docket/_store_calendar.py` among the measured files |
| `git diff HEAD --name-only -- src scripts tests` | exactly `scripts/critical_modules.txt`, `src/docket/domain.py`, `src/docket/schema.py`, `src/docket/store.py` and the 12 given test files; nothing else, and in particular no `src/docket/calendar_plan.py`. (The paths are scoped to `src scripts tests` because Stage 4's documents are still uncommitted in this tree; `docs/progress.md` is checked by `check_reports.py` instead.) |
| `git status --porcelain -- src scripts tests` | the same paths, plus exactly one untracked line, `?? src/docket/_store_calendar.py`: a new file does not appear in `git diff HEAD` |
| `git diff HEAD --numstat -- tests` | twelve rows. Eleven are deletions only: `0\t2` for `test_store.py`, `test_store_migrate.py`, `test_store_links.py` and `test_store_coordination.py`, `0\t1` for `test_prune_store.py`, `test_server.py`, `test_reminder_storage_edges.py`, `test_audit_link_key_contracts.py`, `test_reference_migration.py` and `test_reference_coverage.py`, and `1\t1` for `test_store_safety_coverage.py`, whose marked line becomes `    [pytest.param(3), 99],`. The twelfth, `tests/integration/test_calendar_queue.py`, shows **17 deletions** (the markers) and insertions that are Corrections item 2's three test functions, its three parametrize cases and its one comment line, and nothing else: read that diff rather than counting it |
| `.venv/bin/python docs/verification/probe-07a.py` | two `ok` lines, last line `FAILURES 0` (the probe was corrected on 2026-12-28, Corrections item 3) |
| `.venv/bin/python -m ruff format --check .` | nothing to reformat |
| `.venv/bin/python scripts/check_reports.py --phase 7a` | `Reports OK.` |
| `.venv/bin/python -m pip list \| wc -l` | the same number as before the phase |

Searches. Each must print nothing.

```zsh
git grep --untracked -n -F 'xfail' -- tests
git grep --untracked -n -E 'httpx|requests|urllib|http\.client' -- src
git grep --untracked -n -E 'calendar_plan|DesiredEvent|plan_events|plan_operations|DONE_PREFIX' -- src scripts tests
git grep --untracked -n -i -E 'google|oauth|token' -- src/docket/_store_calendar.py
git grep --untracked -n -E 'astimezone|ZoneInfo|clock\.now|ids\.new_id' -- src/docket/_store_calendar.py
git grep --untracked -n -F 'DOCKET_' -- src/docket/_store_calendar.py
git grep --untracked -n -F 'pragma: no cover' -- src
git grep --untracked -n -E 'Discord|discord' -- src
git grep --untracked -n -i conductor -- src
```

Search 1 is the marker rule: all 32 sites are gone. Search 2 is Stage 7's hard boundary, that no
outbound HTTP arrives before 7c; it prints nothing today, since `src/` has no HTTP client at all.
**Search 3 is the trim**: the planner and every name that belongs to it stay out of 7a entirely,
in the package, in the tooling list and in the tests. It prints nothing today, and it must still
print nothing when you are finished. Searches 4, 5 and 6 keep the new SQL module what it is: no
vendor, no secret, no timezone arithmetic, no clock, no id, no setting. Searches 7, 8 and 9 are
standing rules from Phases 4b and 4e. Nothing here forbids the word `calendar`, which the new
module and the new tables obviously carry.

## Corrections

1. **2026-12-28, the coder's three deviations are approved, and this spec now describes them
   (architect's decision).** The coder reached 100% coverage of the critical modules, found that
   two paths the spec's prose demanded could not be reached without tests the spec did not provide,
   and redesigned rather than add tests, which "Tests to write: None" required of it. All three are
   accepted as written, because each is behaviour-identical to the spec's prose and strictly less
   code than the alternative:

   - **The ordering check folded into the tzinfo condition** (`src/docket/store.py:296-300`).
     Requirement 6 still demands that `end_at` be after `start_at`; the correction is only that
     this is **one** condition with the UTC test, not a separate statement. Restoring a separate
     `if end_at <= start_at: return False` would add a branch whose only purpose is to be covered.
     The behaviour is pinned instead by Corrections item 2's `backwards` and `same-instant` cases.
   - **The malformed-task-id case pushed into SQL** (`src/docket/store.py:1119-1124,1168-1171`,
     `src/docket/_store_calendar.py:65-78,105-110`). `_row_number` returns None, which
     `WHERE task = ?` matches against no row, so `[]` comes out with no Python branch. This was
     never a deviation from a code block: the spec names no function in `_store_calendar.py`, and
     the guide's "Reasonable variations" allows its naming and query shape. Requirement 7 now says
     so, and Corrections item 2's `test_reading_a_task_that_is_not_there_gives_nothing` pins it.
   - **The unused `select_link` helper removed.** Dead code with no caller; removing it is what the
     coverage rule requires.
2. **2026-12-28, nine given cases added, unmarked (architect's defect).** Three behaviours of the
   final code had no deciding test, which made them unpinned and left spot check S13 unable to
   bite. The architect wrote them, in `tests/integration/test_calendar_queue.py`, **after** the
   code existed, so they carry **no `xfail` marker**: a strict marker would XPASS and fail. The
   marker rule applies to the state in which a given file is committed, not to a correction made
   afterwards.

   - `test_a_calendar_write_that_breaks_a_rule_is_refused` gains `backwards`, `same-instant` and
     `action-type` (+3 cases).
   - `test_reading_a_task_that_is_not_there_gives_nothing`, parametrized `gone`, `bad`,
     `wrong-letter`, `empty` (+4 cases), covering both `calendar_writes` and `calendar_links` while
     real rows exist for the real task.
   - `test_failing_with_a_claim_that_does_not_match_changes_nothing` (+1 case), which pins the
     `claimed_at IS ?` guard positively: a worker holding a stale claim cannot release a row that
     was claimed again.
   - `test_the_two_tables_refuse_a_row_that_breaks_their_own_rules` (+1 case), which pins
     requirement 1's `UNIQUE (task, kind)` and four of its `CHECK`s through raw SQL, since the
     tables are the second line of defence and no other test reaches them.

   The counts move with it: given tests **64 cases** (55 marked, 9 unmarked), the whole file
   **45 passed**, and the finished suite **at least 2409 passed** (2364 + 45). The Start line is
   unchanged: it describes the committed package, and the coder confirmed it as
   `2345 passed, 55 xfailed`.
3. **2026-12-28, the probe could not run (architect's defect, found by the coder).**
   `docs/verification/probe-07a.py` passed `sys.argv[2]` to `Store(...)` as a bare `str`;
   `Store.__init__` takes a `pathlib.Path` and `_startup_gate` calls `path.with_name(...)`, so both
   children died with `AttributeError`. Every other probe (05b, 05d, 05e, 05f) wraps its path in
   `Path(...)`, and this one now does too. The rest of the probe was re-traced against the real
   signatures in `src/docket/store.py`; nothing else was wrong. No requirement changed.
