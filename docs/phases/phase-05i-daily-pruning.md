# Phase 5i: The daily pruning job

## Goal

Give the service the one job that deletes. A daily pass removes the follow-up links and the retry keys of tasks that ended more than a year ago, and nothing else: the task, its audit rows, its reminders, posts and digests stay forever, as the triggers already enforce. The run is recorded once per home day in a new `prune_runs` table, so a restart does not prune twice and the owner can see what went. `docket run` starts the job in its own `docket-prune` thread, even before Stage 4 brings a notifier, and `docket prune` runs it by hand. Nothing is sent anywhere and `docket status` does not change. The launchd install is 5j.

Sections: `core`. The `tooling` section runs in the full check.

Follow `docs/phase-conventions.md`. N is 2074, the tests the previous phase left passing.

Start: `.venv/bin/python -m pytest --no-cov -q --ignore=tests/unit/test_pruning.py --ignore=tests/integration/test_prune_store.py --ignore=tests/integration/test_pruning_run.py --ignore=tests/integration/test_service_prune.py --ignore=tests/e2e/test_cli_prune.py` must show **at least 2056 passed and 18 xfailed**, and **1 failed**: `tests/integration/test_store_coordination.py::test_migration_foreign_keys_remain_scoped_to_the_reference_rebuild`, the one affected test that carries no marker (requirement 14), which cannot pass until migration 8 exists. The five ignored files are this phase's new given test files. The 18 xfailed are the marked cases of requirement 13: migration 8 moves every current schema-version pin from 7 to 8, and the service gains a second thread that opens a store. Confirm the real baseline with this command before you write any code and report the number you saw in your progress entry. (The coder's first run measured 2056 passed, 18 xfailed and 0 failed, before that test was corrected; see Corrections.)

## Facts

- **What pruning removes is already decided.** `docs/roadmap.md:16`: "a daily job pruning links and retry keys of tasks ended more than a year ago". `docs/decisions.md:63`: links and keys are "pruned a year after their task ended, by the service's daily job", while "tasks and the audit log stay forever". `docs/architecture.md:90`: "Tasks, audit rows, reminders, posts and digests are never removed ... Links and keys of tasks ended more than a year ago will be pruned by the service (Stage 5)."
- **Only two tables can be deleted from.** Every other table has a `BEFORE DELETE` trigger: `tasks` (`schema.py:51`), `audit_log` (`:61`), `reminders` (`:162`), `posts` (`:190`), `post_reminders` (`:199`), `digests` (`:223`), `digest_tasks` (`:232`), `loop_status` (`:252`). `links` (`schema.py:68`) and `request_keys` (`:79`) have none, by design (`docs/phases/phase-02a-keyed-intake.md:29`), and `tests/integration/test_store_links.py:258` already pins that difference.
- **Keys reference links.** `request_keys.link` is `REFERENCES links (number)` (`schema.py:84`) and `PRAGMA foreign_keys` is ON at every open (`store.py:251`), with no `ON DELETE CASCADE` anywhere, so a task's keys must be deleted before its links or the delete fails.
- **No code deletes today.** A grep for `DELETE FROM` across `src/` finds only `schema.py:143` (the `sqlite_sequence` rows of migration 3). There is no pruning setting in `config.py:34-41` (`data_dir`, `time_zone`, `work_minutes`, `web_port`, `digest_time`).
- **An ended task's `updated_at` is when it ended.** `core.edit_task` refuses a task that is not open (`core.py:236-237`) and `_next_state` refuses every action on an ended task but `reopen` (`core.py:494-505`), so after `done` or `cancelled` only a reopen writes `updated_at` again, and that reopen starts the year over. There is no `ended_at` column.
- **The daily digest is the precedent for a daily job.** `reminders.digest_slot` (`reminders.py:63-65`) takes the home date in the zone, `digests.day` is `NOT NULL UNIQUE` (`schema.py:212`), and `send_digest` only queues when `store.digest(day) is None` (`reminders.py:83`), so a restart finds the row and does nothing. `run_loop` (`reminders.py:186-193`) waits on the caller's `Stop` (`reminders.py:136-141`) for `LOOP_SECONDS = 30` (`:125`).
- **The service has one thread today.** `run_service` (`service.py:15-49`) builds the app, installs SIGTERM/SIGINT handlers that only set `stop`, starts the `docket-loop` thread **only when a notifier is given**, runs uvicorn in the main thread and, in `finally`, sets stop, joins the thread and restores the handlers. `_loop` (`service.py:52-63`) opens its own store through `store.open_store` and swallows every `Exception`. `cli.run` passes `notifier=None` (`cli.py:72`), so the loop does not run at all before Stage 4.
- **The store's shape.** Writes call `_require_write(at)` (`store.py:570-574`), which raises `StoreError(TRANSACTION_MESSAGE)` outside a transaction and `StoreError(INSTANT_MESSAGE)` for a time that is not UTC. `Store.transaction()` (`:270-284`) is `BEGIN IMMEDIATE` and refuses to nest. Stored instants are decoded by `_utc(value, label, identifier)` (`:191-200`), which raises `invalid stored {label}: {identifier}`. Each table's SQL lives in its own private module that never opens a connection or a transaction (`_store_links.py`, `_store_keys.py`, `_store_digests.py`, `_store_loop.py`).
- **Schema version pins.** `SCHEMA_VERSION = len(MIGRATIONS)` (`schema.py:267`) is 7, and thirteen assertions in ten test files pin it. Phase 5f had the same cost and handled it the same way (`docs/phases/phase-05f-visible-loop-status.md:22`). Historical pins at 1, 2, 3 and the planted 99 stay as they are.

## Owner's decisions

- **2026-12-22, in answer to this phase's questions:**
  1. A new `docket.pruning` module, run by `run_service` in its own `docket-prune` thread that starts even with no notifier, plus a manual `docket prune` command. Not a hook in `run_pass`, which would be dead until Stage 4.
  2. Migration 8 adds a `prune_runs` table keyed by the home day, recording the day, the instant and how many links and keys went.
  3. "Ended more than a year ago" is `tasks.updated_at` with the state in `domain.ENDED_STATES`. No audit lookup and no new column.
  4. `domain.PRUNE_AFTER_DAYS = 365`, a code constant. No setting.
  5. Every `request_keys` row naming the task (both the `email` and `agent` clients), then every `links` row of the task, for tasks ended more than a year ago only. The replay window this opens a year later is accepted.
  6. The store is called directly: `core.py` is unchanged and no audit row is written, because nothing about a task changes. The `prune_runs` row is the record.
  7. One transaction per task; a `StoreError` skips that task and names it; any other error ends the run; the service drops a pruning error the way it drops a loop error (`service.py:62`).
  8. `docket status` is unchanged byte-for-byte, including 5h's `Problems:` block. No existing status test is re-pinned.
  9. `docket prune` always prunes, ignoring the day record, records the run, prints one summary line with the counts and exits 0.

## Architect's decisions

- **Deciding and deleting are separate.** `docket.pruning` holds the policy (what is past its year, which day a run belongs to) and `docket.store` holds the SQL. `pruning` opens no connection and `store` decides nothing about the year, so the retention rule is testable without a database and the deletes without a calendar.
- **The job is keyed by the day, but it is idempotent anyway.** Deleting rows twice removes nothing the second time, so the `prune_runs` row is a record and a cheap "not again today", never a correctness guard. That is why `docket prune` may ignore it (decision 9) without any risk.
- **`prune_runs` is keyed by the day alone.** `day TEXT PRIMARY KEY` instead of the `number INTEGER PRIMARY KEY AUTOINCREMENT` plus `day TEXT UNIQUE` that `digests` uses: nothing references a prune run, so it needs no row id, and a new id prefix letter would collide with posts (`p1`). The owner's key is unchanged.
- **A second run on the same day adds to the row.** The counts are what was pruned on that home day and `at` is the last run of the day, so running `docket prune` by hand after the service already ran leaves one row that still tells the truth.
- **Isolation per task, as in Phase 5e.** The candidate ids come from one read that decodes nothing but row numbers, so a corrupt stored time cannot hide a task from the list; each task is then read and pruned on its own, and only `StoreError` skips it. Any other exception still ends the pass, and the thread dies as a loop thread does.
- **The pruner reads the clock once a pass, the command once a run.** `prune` takes `now`; only `prune_due` (the thread) and `docket prune` read `clock.now()`, each exactly once, so `cli.py` goes from three clock reads to four.
- **One `Stop` protocol, and `views` keeps its direction.** `pruning` imports `Stop` from `docket.reminders` rather than declaring a second copy. That is also why `views.prune_lines` takes the two counts and the skipped ids rather than a `PruneResult`: `reminders` already imports `views`, so a `views` → `pruning` import would close the cycle `views` → `pruning` → `reminders` → `views`. Passing numbers and ids keeps every module importing at its top (Phase 5c), with no `TYPE_CHECKING` block, and matches 5h's rule that a line is rendered from counts and ids, never from a record that knows about the store.
- **The thread starts whatever the notifier.** Pruning needs no notifier, and before Stage 4 it is the only thing the service does besides serving, which is also what makes it testable today.
- **This phase is at the top of the architect's limits** (14 requirements, one migration, eleven production files touched, 49 new given test functions) because the owner's answers 1, 2 and 9 put a migration, a thread and a command in one phase. Splitting the store work from the service work was the alternative; the owner chose one phase, and `docs/roadmap.md:16` keeps 5i as one row.

## Requirements

Each number is an acceptance criterion, cited as AC-n.

1. **The retention period.** `src/docket/domain.py` gains `PRUNE_AFTER_DAYS = 365`, after `QUEUE_STALE_MINUTES`. No other value in `domain.py` changes.
2. **Migration 8.** `src/docket/schema.py` gains `MIGRATION_8`, appended to `MIGRATIONS` so `SCHEMA_VERSION` is 8, creating exactly:
   ```sql
   CREATE TABLE prune_runs (
       day TEXT PRIMARY KEY CHECK (date(day) IS day),
       at TEXT NOT NULL,
       links INTEGER NOT NULL CHECK (links >= 0),
       keys INTEGER NOT NULL CHECK (keys >= 0)
   ) STRICT;
   CREATE TRIGGER prune_runs_are_never_removed BEFORE DELETE ON prune_runs
   BEGIN
       SELECT RAISE(ABORT, 'prune runs are never removed');
   END;
   ```
   in that column order. No other table, column, index or trigger changes, and `_store_migrate.py` is not touched: the existing loop applies step 7 on its own.
3. **The records.** `src/docket/store.py` gains two frozen dataclasses, `Pruned` with exactly `links: int`, `keys: int`, and `PruneRun` with exactly `day: date`, `at: datetime`, `links: int`, `keys: int`, in that order, and the constant `PRUNE_RUN_MESSAGE = "invalid prune run"`.
4. **The ended tasks.** `Store.ended_task_ids() -> tuple[str, ...]` returns the id of every task whose `state` is in `domain.ENDED_STATES`, in row-number order, as `t<number>`. It reads no clock, decodes no time (so a corrupt stored time cannot drop a task from the list) and needs no transaction. Its SQL is `_store_tasks.select_ended(connection, states)`, which takes the states as bound parameters and returns `number` only.
5. **Pruning one task.** `Store.prune_task(task_id: str, *, at: datetime) -> Pruned` calls `self._require_write(at)` first, then refuses an unknown task with `StoreError(UNKNOWN_TASK_MESSAGE)`, then deletes that task's `request_keys` rows through `_store_keys.delete_for_task(connection, task)` and then its `links` rows through `_store_links.delete_for_task(connection, task)`, in that order (the foreign key makes the other order fail), and returns `Pruned` with the two row counts. It touches no other table and no other task.
6. **The run record.** `Store.record_prune(day: date, *, at: datetime, links: int, keys: int) -> None` calls `_require_write(at)`, refuses a negative `links` or `keys` with `StoreError(PRUNE_RUN_MESSAGE)` before any SQL, and writes through `_store_prunes.save_run(connection, day, at, links, keys)`: one row per day, where a second write for the same day adds its counts to the row and replaces `at`. `Store.prune_run(day: date) -> PruneRun | None` reads it back through `_store_prunes.select_run(connection, day)`, decoding `at` with the store's existing decoder so a bad stored value raises `StoreError("invalid stored prune time: <the day, as YYYY-MM-DD>")`, naming only the day. Both modules live in a new `src/docket/_store_prunes.py`, which opens no connection and no transaction and decodes nothing.
7. **The pruning module.** A new `src/docket/pruning.py`, listed in `scripts/critical_modules.txt`, with:
   - `PRUNE_SECONDS = 300`, the seconds the job waits between passes;
   - a frozen dataclass `PruneResult` with `day: date`, `links: int`, `keys: int`, `skipped: tuple[str, ...] = ()`;
   - `cutoff(now: datetime) -> datetime`, `now` less `domain.PRUNE_AFTER_DAYS` days;
   - `home_day(now: datetime, zone: str) -> date`, the date `now` falls on in `zone`.
   It imports `Stop` from `docket.reminders` at the module top, holds no sentence, opens no store of its own and makes no notifier call.
8. **One pass.** `pruning.prune(store: Store, *, zone: str, now: datetime) -> PruneResult` reads no clock and:
   - takes `before = cutoff(now)` and `day = home_day(now, zone)`;
   - for each id from `store.ended_task_ids()`, reads the task and, only when its `updated_at` is strictly before `before`, calls `store.prune_task(task_id, at=now)` inside its own `store.transaction()`, adding the counts;
   - catches `StoreError` for one task only, leaving that task's rows alone and adding its id to `skipped` in the order the ids came; any other exception ends the pass;
   - then records the run with `store.record_prune(day, at=now, links=..., keys=...)` in its own transaction, even when nothing was pruned;
   - returns `PruneResult(day, links, keys, skipped)`.
   A task ended exactly `PRUNE_AFTER_DAYS` days before `now` keeps its rows; one second older loses them. An open or in-progress task is never touched, however old.
9. **Once a home day.** `pruning.prune_due(store: Store, *, zone: str) -> PruneResult | None` reads `clock.now()` exactly once, through the module, and returns `None` without pruning when `store.prune_run(home_day(now, zone))` is not `None`; otherwise it returns `prune(store, zone=zone, now=now)`.
10. **The job.** `pruning.run_prunes(store: Store, *, zone: str, stop: Stop) -> int` runs `prune_due` while `stop` is not set, waiting `PRUNE_SECONDS` on `stop` after each pass, and returns how many passes it ran: 0 when the stop is already set, and the pass count when a wait returns true. It adds no sleep, thread or signal of its own.
11. **The service thread.** `src/docket/service.py` gains `PRUNE_THREAD = "docket-prune"` and starts that thread **always**, with or without a notifier, after the signal handlers are installed and before `server.run_app`, and joins it in the same `finally` that joins the loop thread, after `stop.set()`. Its target, a private `_prunes`, opens its own store through `store.open_store(settings)` (reached through the module) and calls `pruning.run_prunes(opened, zone=zone, stop=stop)`, dropping every `Exception` exactly as `_loop` does, so a pruning failure leaves the API serving and says nothing. `run_service` prints no new line, keeps its signature, and still starts the loop thread only when a notifier is given.
12. **The command.** `docket prune` reads the settings and home zone through `_home()`, opens the store through `_store(settings)`, reads `clock.now()` exactly once inside that block, calls `pruning.prune(store, zone=home, now=now)` (through the module, so a test can replace it in one place) and prints each line of `views.prune_lines(result)`. It exits 0 whatever was pruned, including nothing; a `ConfigError` or `StoreError` still prints its message to stderr and exits 1, so the zone is refused before the data folder is made. `views.prune_lines(links: int, keys: int, skipped: tuple[str, ...]) -> list[str]` returns `[f"Pruned {links} link(s) and {keys} retry key(s)."]`, with `link`/`links` and `retry key`/`retry keys` chosen by the count, followed by `"Skipped tasks: " + ", ".join(skipped)` only when `skipped` is not empty; the command passes `result.links`, `result.keys` and `result.skipped`. No line carries a title, a path or the text of an exception.
13. **Given markers.** The given files carry 63 strict `xfail` markers, each with the reason `Phase 5i given test: remove this marker`: 49 in the five new files (`tests/unit/test_pruning.py` 7, `tests/integration/test_prune_store.py` 17, `tests/integration/test_pruning_run.py` 11, `tests/integration/test_service_prune.py` 6, `tests/e2e/test_cli_prune.py` 8) and 14 on re-pinned cases, one of them inside a `pytest.param`. Delete all 63 once requirements 1 to 12 are done, and change nothing else in those files: the `MARK` and `MARK_5I` constants stay, even where nothing uses them any more. A strict marker on a passing test fails the run, so `check.py` tells you when. The finished state is **not** judged by a line count: it is that `git grep -n "reason=MARK" -- tests` finds nothing, and that `git diff HEAD -- <each given file>` shows only removed marker lines, plus the one `pytest.param(3, marks=...)` → `pytest.param(3)` edit in `tests/integration/test_store_safety_coverage.py`, which git necessarily reports as one line changed rather than one removed. Grep for `reason=MARK`, not for the reason text: the `MARK` and `MARK_5I` constants hold that text and stay in place, so a text search still matches all sixteen files. Then append the progress entry for `## Phase 5i: The daily pruning job (YYYY-MM-DD)` at the end of `docs/progress.md`.
14. **Same answers everywhere else.** `docket status`, `docket run`, `docket serve`, the API, the reminder loop, the digest, every reminder rule and every other stored row are unchanged; `core.py`, `reminders.py`, `problems.py`, `server.py`, `web.py`, `_store_migrate.py`, `_store_loop.py` and `config.py` are not edited. No audit row is written for a prune, no setting is added, nothing is sent and no notifier is called. Exactly **15** existing tests change, all of them given files committed with this spec, and no other existing test may be touched:
    - **13 schema-version pins** in ten files, moved from 7 to 8 (`test_store.py` 2, `test_store_links.py` 2, `test_store_migrate.py` 2, `test_store_coordination.py` 1, `test_store_safety_coverage.py` 1, `test_server.py` 1, `test_reminder_storage_edges.py` 1, `test_audit_link_key_contracts.py` 1, `test_reference_migration.py` 1, `test_reference_coverage.py` 1);
    - **the foreign-key observation**, `test_store_coordination.py::test_migration_foreign_keys_remain_scoped_to_the_reference_rebuild`, whose list gains `(7, 1)` because migration 8 runs one more `CREATE TABLE` with foreign keys on (only migration 3 turns them off). It is corrected in place and carries **no** marker, since it passes as soon as migration 8 exists and a strict marker would then XPASS;
    - **the service's store-opening test**, `test_service.py::test_the_loop_opens_its_own_store_in_its_own_thread`, which now expects both `docket-loop` and `docket-prune` to open one.

    Nothing else in the schema is observed by an existing test: `tests/reminder_storage_cases.py:40` builds its table list from `sqlite_master` at run time and compares one database with itself, and `tests/integration/test_domain_schema.py` reads named tables only, so neither sees `prune_runs`.

## Given files

Already committed with this spec; never change them, except the markers of requirement 13.

| File | What it is |
|---|---|
| `tests/unit/test_pruning.py` | The retention constant, `cutoff`, `home_day`, `PruneResult` and `views.prune_lines` |
| `tests/integration/test_prune_store.py` | Migration 8, `ended_task_ids`, `prune_task`, `record_prune` and `prune_run` against a real store |
| `tests/integration/test_pruning_run.py` | `pruning.prune`, `prune_due` and `run_prunes` against a real store |
| `tests/integration/test_service_prune.py` | The `docket-prune` thread inside `run_service` |
| `tests/e2e/test_cli_prune.py` | `docket prune` end to end |
| `tests/integration/test_store.py` | Re-pinned: `test_the_names` and `test_opening_makes_a_private_file_in_wal_mode` expect version 8 |
| `tests/integration/test_store_links.py` | Re-pinned: `test_the_names` and `test_a_version_1_database_moves_to_version_2_keeping_its_tasks` |
| `tests/integration/test_store_migrate.py` | Re-pinned: `test_each_open_migrates_once_through_the_module` and `test_a_current_store_migrates_to_no_change` |
| `tests/integration/test_store_coordination.py` | Re-pinned: `test_two_processes_initialize_the_same_database_once` (all four cases), and `test_migration_foreign_keys_remain_scoped_to_the_reference_rebuild`, whose observed list gains `(7, 1)` and which carries no marker |
| `tests/integration/test_store_safety_coverage.py` | Re-pinned: the `planted=3` case of `test_reference_rebuild_rechecks_the_version_before_its_sql` only |
| `tests/integration/test_server.py` | Re-pinned: `test_building_the_app_opens_the_store_once_to_migrate_it` |
| `tests/integration/test_reminder_storage_edges.py` | Re-pinned: `test_inactive_and_empty_legacy_plans_upgrade_without_clock_or_ids` |
| `tests/integration/test_audit_link_key_contracts.py` | Re-pinned: `test_legacy_reference_upgrade_keeps_the_store_preflight` |
| `tests/integration/test_reference_migration.py` | Re-pinned: `test_migration_preserves_rows_ids_sequences_and_invariants` (both cases) |
| `tests/integration/test_reference_coverage.py` | Re-pinned: `test_version_one_keeps_its_rows_through_every_migration` |
| `tests/integration/test_service.py` | Re-pinned: `test_the_loop_opens_its_own_store_in_its_own_thread` now expects both threads |
| `docs/verification/probe-05i.py` | The verifier's probe |

The given tests check that:

- the year is 365 days, the cutoff is that far before now, and the home day is the day in the home zone, including a UTC instant that is still the day before in New York;
- each count renders its own line, with `link` and `retry key` for one and the plural for none and for three, and a skipped task gets its own second line;
- `prune_runs` holds exactly `day`, `at`, `links`, `keys`, and its rows cannot be deleted;
- only ended tasks are listed, in row-number order, and an empty store lists none;
- `prune_task` removes every link and key of its task, counts them, leaves every other task's rows and the task row itself untouched, refuses to run outside a transaction, refuses a time that is not UTC, and refuses an unknown task;
- a run is recorded and read back, a second run on the same day adds its counts and moves the instant in one row, a negative count is refused, recording outside a transaction is refused, and a bad stored instant is refused by naming only the day;
- a task ended a year and a second ago loses its link and key, a task ended exactly a year ago keeps them, an open or in-progress task keeps them however old, and the task rows themselves are never removed;
- a task whose stored time is corrupt is skipped and named while every other task is still pruned in the same pass;
- the run is recorded with the home day and the counts, even when nothing was pruned;
- `prune_due` prunes once a home day, returns `None` the second time, and prunes again on the next home day;
- `run_prunes` runs one pass per wake, waits `PRUNE_SECONDS`, reads the clock once a pass, records a run for each new home day it crosses, and runs no pass at all when the stop is already set;
- the `docket-prune` thread runs with no notifier, prunes what is past its year, opens its own store in its own thread, dies alone and silently when the store cannot be opened, ends on SIGTERM and on SIGINT with the handlers restored, and is stopped when the API itself fails;
- `docket prune` prints one summary line, removes nothing on an empty store or within the year, records the run on the home day, runs again on a day already pruned, names a task it had to skip, exits 1 on a newer store and refuses a missing zone before the data folder exists.

Given test count: **49** new test functions (57 cases: `test_pruning.py` 7 functions and 12 cases; `test_prune_store.py` 17 and 18; `test_pruning_run.py` 11 and 12; `test_service_prune.py` 6 and 7; `test_cli_prune.py` 8 and 8), plus the **15** re-pinned test functions (19 cases), 14 of them behind markers. Before you start, the five new files cannot be imported (they are ignored by the Start command) and the eleven re-pinned files show 18 xfailed with their other tests passing, **except** the foreign-key observation of requirement 14, which has no marker and fails until migration 8 exists: on a first run the Start command therefore shows 1 failed as well (see Corrections).

## Tests to write

None are required: the given tests and the probe cover requirements 1 to 12 and every line and branch they add. If a private helper you add has a branch they miss, cover it in a new `tests/unit/test_pruning_more.py` or `tests/integration/test_prune_store_more.py`, never by changing a given test.

## Scope

| Path | Change |
|---|---|
| `src/docket/pruning.py` | create: requirements 7, 8, 9 and 10 |
| `src/docket/_store_prunes.py` | create: requirement 6's SQL |
| `src/docket/schema.py` | edit: requirement 2 |
| `src/docket/domain.py` | edit: requirement 1 |
| `src/docket/store.py` | edit: requirements 3, 4, 5 and 6 |
| `src/docket/_store_tasks.py` | edit: `select_ended` (requirement 4) |
| `src/docket/_store_keys.py` | edit: `delete_for_task` (requirement 5) |
| `src/docket/_store_links.py` | edit: `delete_for_task` (requirement 5) |
| `src/docket/service.py` | edit: requirement 11 |
| `src/docket/views.py` | edit: `prune_lines` (requirement 12) |
| `src/docket/cli.py` | edit: the `prune` command (requirement 12) |
| `scripts/critical_modules.txt` | edit: add `pruning.py` and `_store_prunes.py` |
| the five new given test files | delete the 49 markers only |
| the eleven re-pinned given test files | delete the 14 markers only (in `test_store_safety_coverage.py` that means `pytest.param(3, marks=...)` → `pytest.param(3)`, which git reports as a changed line) |
| `tests/unit/test_pruning_more.py`, `tests/integration/test_prune_store_more.py` | create, only if you need them |
| `docs/progress.md` | append your entry |

## Out of scope

- The launchd install, the plist and anything that starts the service at login (5j).
- Any change to `docket status`, its four lines or 5h's `Problems:` block, and any new problem code for a prune that failed or is overdue.
- Deleting anything else, ever: no task, audit, reminder, post, digest, `digest_tasks`, `post_reminders` or `loop_status` row, no `VACUUM`, no archive table, no export, and no change to a trigger.
- Pruning by a route other than the ended-task rule: no age limit on open tasks, no cap on how many tasks a pass may prune, no "prune now" flag, option or output format (`--dry-run`, `--json`, `--since`), and no non-zero exit for a skipped task.
- Any setting (`DOCKET_PRUNE_*`), any audit row for a prune, any `core.py` change, any notifier call and any message sent anywhere.
- Any change to `reminders.py` (including `run_pass` and `PassResult`), `problems.py`, `_store_migrate.py`, `_store_loop.py`, `server.py`, `web.py`, `config.py` or the MCP server; no watcher that restarts a dead thread.
- Any change to a given file beyond the markers, to `AGENTS.md` or to the design docs.

## Rules that bite

- **This is the one place in the app that deletes.** Delete only `request_keys` and then `links`, only by `task`, and only for a task the rule has judged. Every other table refuses a delete at the database, and a test that sees one is a defect, not a trigger to change.
- **Keys before links.** `request_keys.link` references `links` and foreign keys are on, so the other order raises `sqlite3.IntegrityError` for a key that names a link.
- **Nothing leaves the machine**: no socket, no notifier, no Discord. The job reads the store, deletes and writes one row.
- **Error messages are constant text plus identifiers**: `invalid prune run`, `invalid stored prune time: <day>`, `unknown task`, and the skipped line names task ids only. Never a title, a path, a client, a retry key or a library's text.
- **Time from one place**: `clock.now()` is read once in `prune_due` and once in `docket prune`, through the module; `prune`, `store.py`, `_store_prunes.py` and `views.prune_lines` read no clock at all. The given tests pass exactly one moment per command, so a second read raises `StopIteration`.
- **One transaction per task, never nested.** `Store.transaction()` refuses to nest, so do not wrap the whole pass in one; `prune` opens one per pruned task and one for the record.
- **Critical modules**: `pruning.py` and `_store_prunes.py` (once listed), plus `domain.py`, `schema.py`, `store.py`, `_store_tasks.py`, `_store_keys.py`, `_store_links.py` and `service.py` are critical; every line and branch is covered, with no `pragma: no cover`. `store.task()` after `ended_task_ids()` can never be `None`, so cast its result as `_task_from` does (`store.py:610`) instead of branching on `None`, which no test could reach.
- **Table modules stay dumb**: `select_ended`, `delete_for_task`, `save_run` and `select_run` each run one statement with bound parameters and return rows or a cursor; the counting, the ordering decision and every decode stay in `Store`.
- **The thread is the loop's twin**: daemonless, named, started inside the same `try`, stopped by the same `stop`, joined in the same `finally`, and its exceptions dropped the same way. uvicorn takes signals only in the main thread, so do not install a handler anywhere else.
- If you stop before finishing, still write the progress entry with a `Stopped:` first follow-up (`docs/phase-conventions.md`, "When you stop").
- Commands start with `.venv/bin/python`; no bare `python3`, `pytest` or `ruff`.

## Acceptance

| Command | Must show |
|---|---|
| `.venv/bin/python -m pytest --no-cov -q --ignore=tests/unit/test_pruning.py --ignore=tests/integration/test_prune_store.py --ignore=tests/integration/test_pruning_run.py --ignore=tests/integration/test_service_prune.py --ignore=tests/e2e/test_cli_prune.py` (before you start) | at least `2056 passed`, `18 xfailed`, 0 failed |
| `.venv/bin/python scripts/check.py --first core` | last line `All checks passed.`; summary lists `tests (core): passed`; at least 2131 passed, 0 failed, 0 skipped, 0 xfailed |
| `.venv/bin/python -m pytest tests/unit/test_pruning.py tests/integration/test_prune_store.py tests/integration/test_pruning_run.py tests/integration/test_service_prune.py tests/e2e/test_cli_prune.py --no-cov -q` | at least `57 passed`, 0 failed |
| `.venv/bin/python -m coverage report --include=src/docket/pruning.py,src/docket/_store_prunes.py,src/docket/store.py,src/docket/schema.py,src/docket/domain.py,src/docket/_store_tasks.py,src/docket/_store_keys.py,src/docket/_store_links.py,src/docket/service.py,src/docket/cli.py --fail-under=100`, right after `check.py` | exit 0, `TOTAL` at `100%` |
| `.venv/bin/python docs/verification/probe-05i.py` | last line `FAILURES 0` |
| `grep -c "^## Phase 5i: " docs/progress.md` | `1` |
| `.venv/bin/python scripts/check_reports.py --phase 5i` | `Reports OK.` |
| `git diff HEAD --stat -- docs/verification/probe-05i.py tests/notifier_cases.py tests/loop_cases.py tests/fakes.py tests/support.py tests/conftest.py tests/sections.toml tests/startup_cases.py tests/reference_cases.py docs/reviews AGENTS.md pyproject.toml scripts/check.py scripts/tooling_modules.txt src/docket/reminders.py src/docket/problems.py src/docket/core.py src/docket/server.py src/docket/web.py src/docket/config.py src/docket/_store_migrate.py src/docket/_store_loop.py` | no output |
| `git grep -n "reason=MARK" -- tests` | no output: every one of the 63 markers is gone (the `MARK` and `MARK_5I` constants stay, so do not grep for the reason text) |
| `git diff HEAD --numstat -- tests/unit/test_pruning.py tests/integration/test_prune_store.py tests/integration/test_pruning_run.py tests/integration/test_service_prune.py tests/e2e/test_cli_prune.py` | `0	7`, `0	17`, `0	11`, `0	6` and `0	8` for those paths, in that order: pure deletions, because each marker is a line of its own |
| `git diff HEAD -- tests/integration/test_store.py tests/integration/test_store_links.py tests/integration/test_store_migrate.py tests/integration/test_store_coordination.py tests/integration/test_store_safety_coverage.py tests/integration/test_server.py tests/integration/test_reminder_storage_edges.py tests/integration/test_audit_link_key_contracts.py tests/integration/test_reference_migration.py tests/integration/test_reference_coverage.py tests/integration/test_service.py` | only removed `@pytest.mark.xfail(reason=MARK_5I, strict=True)` lines, 13 of them, plus the 14th marker as the single changed line `pytest.param(3, marks=...)` → `pytest.param(3)` in `test_store_safety_coverage.py`. No added line, no other removed line, and every `MARK_5I` constant still present |
| `git status --short` | only the Scope paths |

### Searches

Each prints nothing.

```zsh
git grep --untracked -n -E 'import (socket|ssl|http|urllib|requests|httpx)([^A-Za-z_]|$)|from (socket|ssl|http|urllib|requests|httpx)([^A-Za-z_]|$)' -- src
git grep --untracked -n -E 'print\(|logging|logger|warnings\.warn' -- src ':!src/docket/cli.py'
git grep --untracked -n -E 'datetime\.now|datetime\.utcnow|date\.today|time\.time\(|from docket\.(clock|ids) import' -- src ':!src/docket/clock.py'
git grep --untracked -n -E 'pragma: no cover|noqa' -- src/docket/pruning.py src/docket/_store_prunes.py src/docket/store.py src/docket/schema.py src/docket/domain.py src/docket/_store_tasks.py src/docket/_store_keys.py src/docket/_store_links.py src/docket/service.py src/docket/views.py src/docket/cli.py
git grep --untracked -n -E 'notifier|Notifier|sqlite3|connect\(|threading|signal' -- src/docket/pruning.py
git grep --untracked -n -E 'DELETE FROM (tasks|audit_log|reminders|posts|post_reminders|digests|digest_tasks|loop_status)|VACUUM|DROP TABLE|ALTER TABLE' -- src
git grep --untracked -n -E 'DOCKET_PRUNE|PRUNE_AFTER|prune' -- src/docket/config.py src/docket/core.py src/docket/reminders.py src/docket/problems.py
git grep --untracked -n -E 'audit|INSERT INTO audit_log' -- src/docket/pruning.py src/docket/_store_prunes.py
```

Four searches name their lines instead of printing nothing:

```zsh
git grep --untracked -c 'clock.now()' -- src/docket/cli.py
git grep --untracked -c 'clock.now()' -- src/docket/pruning.py
git grep --untracked -n -E 'DELETE FROM' -- src/docket
git grep --untracked -n 'PRUNE_SECONDS' -- src/docket
```

The first must print `src/docket/cli.py:4`: the three commands that read the clock today still read it once each, and `prune` is the fourth. The second must print `src/docket/pruning.py:1`: `prune_due` is the only clock read in the module, and `prune` takes its instant from the caller. The third must print exactly three lines: `src/docket/schema.py:143`, migration 3's `DELETE FROM sqlite_sequence`, which is the only delete in the app today, plus one `DELETE FROM request_keys` in `_store_keys.py` and one `DELETE FROM links` in `_store_links.py`. The fourth must print exactly two lines, both in `pruning.py` (the constant and its use in `run_prunes`), since the wait belongs to the job and not to the service.

## Corrections

**2026-12-22, after the coder stopped on two given-file defects and one unrunnable gate** (`docs/progress.md`, the Phase 5i entry). The implementation was right in both cases; the spec package was wrong. Nothing in requirements 1 to 12 changed, so no production code needs to change.

1. **The home-day test contradicted requirement 8** (AC-8/AC-9). `tests/integration/test_pruning_run.py::test_the_run_is_recorded_with_the_home_day_and_the_counts` pruned a task that ended at `OLD` (`2025-12-22T15:59:59Z`) with `now = 2026-12-22T02:00:00Z`, whose cutoff is `2025-12-22T02:00:00Z`: `OLD` is **after** that cutoff, so requirement 8 keeps the task and the given test's `links=1, keys=1` was impossible. The test now uses two new constants, `EARLY = 2026-12-22T02:00:00Z` (still 21:00 on the 21st in New York) and `LONG_GONE = 2024-01-01T12:00:00Z`, which is far past that cutoff, and also asserts that no run is recorded for `DAY`. Its intent and its AC mapping are unchanged: the run is recorded under the **home** day, not the UTC day. Every other test in the five new files was re-checked against `cutoff(now)`; no other one had the mismatch.
2. **A fifteenth existing test is affected** (AC-2/AC-14). `tests/integration/test_store_coordination.py::test_migration_foreign_keys_remain_scoped_to_the_reference_rebuild` records one `(user_version, foreign_keys)` pair per `CREATE TABLE` run during migration, and migration 8 adds one. Its list now ends `(6, 1), (7, 1)`. It carries **no** marker, because it passes the moment migration 8 exists; a strict marker would XPASS and fail the run. Requirement 14 now names all 15 affected tests and records that nothing else observes the schema. A fresh run of the Start command from the committed baseline therefore shows `1 failed` for this test alongside the 18 xfailed, until migration 8 exists; that is expected and is not a reason to stop.
3. **The numstat gates for the re-pins could not pass** (AC-13). A marker removed from inside `pytest.param(3, marks=...)` is a changed line, which git reports as `1 1`, never `0 1`, so the old gate was unsatisfiable, as the coder's third follow-up says. AC-13 is now stated as the finished state (no `reason=MARK` left anywhere in `tests/`, and a `git diff` showing only removed marker lines plus that one changed line), the Acceptance table gains `git grep -n "reason=MARK" -- tests` with no output, and the re-pin row is a `git diff` review rather than a numstat count. The gate greps `reason=MARK` rather than the reason text, because the `MARK` and `MARK_5I` constants keep that text by design. The coder's reported deviation about `1 1` is **accepted and is no longer a deviation**: it is what this spec now requires.

**Live again for the coder:** the whole Acceptance table except its first row (the baseline, already measured at 2056 passed and 18 xfailed), plus `.venv/bin/python scripts/check_reports.py --phase 5i`. The two corrected tests are given files: do not edit them again. Update the Phase 5i entry in `docs/progress.md` in place — the same single entry, with the two `Stopped:` follow-up lines removed and the counts as they then stand (2131 passed is the expected total) — and keep the third follow-up only if you still consider it a deviation under the corrected AC-13.
