# Verification guide: Phase 5i (the daily pruning job)

Spec: `docs/phases/phase-05i-daily-pruning.md`. Follow `docs/phase-conventions.md` ("For the verifier"). Never connect to Google, Microsoft Graph, the shared Discord service, Discord, the email service or Conductor, never read the Keychain, and never open the real data folder.

## 1. Coder ran

Stop with FAIL ("the coder did not run") if this is missing:

- `grep -c "^## Phase 5i: " docs/progress.md` prints `1`

Stop with FAIL ("the coder stopped") if that entry's first `Follow-ups` line starts with `Stopped:`, as "A stopped coder" in `docs/phase-conventions.md` says. With no entry, `git status --short` tells "the coder did not run" (no Scope path changed) from "the coder broke off without reporting" (Scope paths changed; name them under `For the architect`).

Stop with FAIL ("the baseline is not committed") if `git ls-files --error-unmatch docs/phases/phase-05i-daily-pruning.md tests/unit/test_pruning.py tests/integration/test_prune_store.py tests/integration/test_pruning_run.py tests/integration/test_service_prune.py tests/e2e/test_cli_prune.py docs/verification/probe-05i.py` fails: the diff gates can only be judged against a committed spec and given files. If the coder's work is already committed (a commit after the spec's, and a clean tree), judge every `git diff HEAD` gate against the spec's commit instead (`git log --diff-filter=A --format=%h -1 -- docs/phases/phase-05i-daily-pruning.md`), and the `git status --short` gate with `git diff <that commit> --name-status`.

## 2. Gates

Run each from the repository root, in this order: `.venv/bin/python scripts/accept.py --phase 5i --guide` runs them and the searches, one line each. Given test count: 49 new test functions (57 cases), plus 15 re-pinned (19 cases), 14 of them behind markers and the foreign-key observation corrected in place without one (see the spec's Corrections). Every count below is a floor: the architect had no shell and did not measure them.

| # | Command | Must show |
|---|---|---|
| G1 | `.venv/bin/python -m pytest --no-cov -q --ignore=tests/unit/test_pruning.py --ignore=tests/integration/test_prune_store.py --ignore=tests/integration/test_pruning_run.py --ignore=tests/integration/test_service_prune.py --ignore=tests/e2e/test_cli_prune.py` | at least 2074 passed, 0 failed, 0 xfailed (the coder's first baseline run showed 2056 passed and 18 xfailed; with the corrected given files a fresh baseline also shows 1 failed, the unmarked foreign-key observation of the spec's Corrections, which passes only once migration 8 exists; the coder's `*_more.py` tests add to the count) |
| G2 | `.venv/bin/python scripts/check.py --first core` | last line `All checks passed.`; summary lists `tests (core): passed`; at least 2131 passed, 0 failed, 0 skipped, 0 xfailed |
| G3 | `.venv/bin/python -m pytest tests/unit/test_pruning.py tests/integration/test_prune_store.py tests/integration/test_pruning_run.py tests/integration/test_service_prune.py tests/e2e/test_cli_prune.py --no-cov -q` | at least `57 passed`, 0 failed |
| G4 | `.venv/bin/python -m coverage report --include=src/docket/pruning.py,src/docket/_store_prunes.py,src/docket/store.py,src/docket/schema.py,src/docket/domain.py,src/docket/_store_tasks.py,src/docket/_store_keys.py,src/docket/_store_links.py,src/docket/service.py,src/docket/cli.py --fail-under=100`, right after `check.py` | exit 0, `TOTAL` at `100%` |
| G5 | `.venv/bin/python docs/verification/probe-05i.py` | every line ends in `ok`; last line `FAILURES 0` |
| G6 | `grep -c "^## Phase 5i: " docs/progress.md` | `1` |
| G7 | `.venv/bin/python scripts/check_reports.py --phase 5i` | `Reports OK.` |
| G8 | `git diff HEAD --stat -- docs/verification/probe-05i.py tests/notifier_cases.py tests/loop_cases.py tests/fakes.py tests/support.py tests/conftest.py tests/sections.toml tests/startup_cases.py tests/reference_cases.py docs/reviews AGENTS.md pyproject.toml scripts/check.py scripts/tooling_modules.txt src/docket/reminders.py src/docket/problems.py src/docket/core.py src/docket/server.py src/docket/web.py src/docket/config.py src/docket/_store_migrate.py src/docket/_store_loop.py` | no output |
| G9 | `git grep -n "reason=MARK" -- tests` | no output: all 63 markers are gone (`git grep` exits 1 with no match, which is the pass here). Do not grep the reason text: the `MARK` and `MARK_5I` constants keep it on purpose |
| G9b | `git diff HEAD --numstat -- tests/unit/test_pruning.py tests/integration/test_prune_store.py tests/integration/test_pruning_run.py tests/integration/test_service_prune.py tests/e2e/test_cli_prune.py` | `0	7`, `0	17`, `0	11`, `0	6` and `0	8` for those five paths: pure deletions, since each marker is its own line |
| G10 | `git diff HEAD -- tests/integration/test_store.py tests/integration/test_store_links.py tests/integration/test_store_migrate.py tests/integration/test_store_coordination.py tests/integration/test_store_safety_coverage.py tests/integration/test_server.py tests/integration/test_reminder_storage_edges.py tests/integration/test_audit_link_key_contracts.py tests/integration/test_reference_migration.py tests/integration/test_reference_coverage.py tests/integration/test_service.py` | read the diff: exactly 13 removed `@pytest.mark.xfail(reason=MARK_5I, strict=True)` lines, plus the 14th marker as the one changed line `pytest.param(3, marks=...)` → `pytest.param(3)` in `test_store_safety_coverage.py` (git reports a changed line as `1 1`, which is correct here and **not** a finding). No added line, no other removed line, every `MARK_5I` constant still present. A numstat count is not the gate |
| G11 | `git status --short` | only the Scope paths |
| G12 | `.venv/bin/python -m pip list --format=freeze \| wc -l` | `52` (no package is added) |
| G13 | `.venv/bin/python -c "import docket.schema as s; print(len(s.MIGRATIONS), s.SCHEMA_VERSION)"` | `8 8` |
| G14 | `.venv/bin/python -c "import docket.pruning as p, inspect; print(sorted(inspect.signature(p.prune).parameters))"` | `['now', 'store', 'zone']` |
| G15 | `.venv/bin/python -c "import docket.service as s; print(s.PRUNE_THREAD, s.LOOP_THREAD)"` | `docket-prune docket-loop` |

(In the table, `\|` is a `|` in the command.)

## 3. Spot checks

For a module under `src/`, write the change as an exact old and new text in the module the coder wrote and run `.venv/bin/python scripts/spot_check.py <module> --old '<old>' --new '<new>' --test '<deciding test>' --row S<n>`; it restores the module and prints one line. For any other file:
1. Copy the module outside the repository.
2. Make the change described in the module the coder wrote.
3. Run the deciding test with `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m pytest '<test>' --no-cov -q --tb=line`, and confirm it fails with the "Broken" value; rerun with `-vv` only when it doesn't.
4. Restore the module from your copy, delete `src/docket/__pycache__`, and confirm `git diff` is as before.

A different failure from the "Broken" column is a note, not a finding; a pass is a finding.

| # | Module | Change | Deciding test | Correct | Broken |
|---|---|---|---|---|---|
| S1 | `domain.py` | set `PRUNE_AFTER_DAYS = 364` | `tests/unit/test_pruning.py::test_the_retention_period_is_a_year` | 365 days | `assert 364 == 365` |
| S2 | `pruning.py`, `prune` | compare the task's `updated_at` with `<=` instead of `<` | `tests/integration/test_pruning_run.py::test_a_task_ended_exactly_a_year_ago_keeps_its_rows` | exactly a year old is kept | `assert PruneResult(day=..., links=1, keys=1) == PruneResult(day=..., links=0, keys=0)` |
| S3 | `pruning.py`, `prune` | drop the state test, pruning every task past the cutoff | `tests/integration/test_pruning_run.py::test_an_open_task_keeps_its_rows_however_old[open]` | an open task keeps its rows | `assert (0, False) == (1, True)` |
| S4 | `pruning.py`, `prune` | let a `StoreError` from one task end the pass | `tests/integration/test_pruning_run.py::test_a_task_with_a_bad_stored_time_is_skipped_and_named_while_the_others_are_pruned` | one bad task is skipped and named | `StoreError: invalid stored task time: t2` |
| S5 | `pruning.py`, `prune` | record the run only when something was pruned | `tests/integration/test_pruning_run.py::test_a_run_with_nothing_to_prune_is_still_recorded` | an empty run is still recorded | `assert None == PruneRun(...)` |
| S6 | `pruning.py`, `prune_due` | prune whatever the day's record says | `tests/integration/test_pruning_run.py::test_prune_due_runs_once_a_home_day` | the second call does nothing | `assert PruneResult(...) is None` |
| S7 | `pruning.py`, `home_day` | take the date of `now` in UTC instead of in `zone` | `tests/unit/test_pruning.py::test_the_home_day_is_the_day_in_the_home_zone[home-day-before]` | the home zone decides the day | `assert date(2026, 12, 22) == date(2026, 12, 21)` |
| S8 | `pruning.py`, `run_prunes` | wait `30` instead of `PRUNE_SECONDS` | `tests/integration/test_pruning_run.py::test_run_prunes_runs_a_pass_until_the_stop_is_set` | 300 seconds between passes | `assert [30, 30] == [300, 300]` |
| S9 | `store.py`, `ended_task_ids` | return every task, whatever its state | `tests/integration/test_prune_store.py::test_only_ended_tasks_are_listed` | only done and cancelled | `assert ('t1', 't2', 't3', 't4') == ('t3', 't4')` |
| S10 | `store.py`, `prune_task` | delete the links before the keys | `tests/integration/test_prune_store.py::test_pruning_a_task_removes_its_links_and_keys_and_counts_them` | keys go first | `sqlite3.IntegrityError: FOREIGN KEY constraint failed` |
| S11 | `store.py`, `prune_task` | prune every task's rows, not just this task's | `tests/integration/test_prune_store.py::test_pruning_one_task_keeps_every_other_tasks_rows` | one task only | `assert [] == ['t1']` |
| S12 | `store.py`, `record_prune` | replace the counts instead of adding them | `tests/integration/test_prune_store.py::test_a_second_run_on_the_same_day_adds_its_counts_and_moves_the_instant` | the day's counts add up | `assert PruneRun(..., links=1, keys=4) == PruneRun(..., links=4, keys=6)` |
| S13 | `store.py`, `prune_run` | read `at` with `datetime.fromisoformat` instead of the store's decoder | `tests/integration/test_prune_store.py::test_a_bad_stored_prune_time_is_refused` | a constant `StoreError` naming the day | `Failed: DID NOT RAISE StoreError` (or a `ValueError`) |
| S14 | `schema.py`, `MIGRATION_8` | drop the `prune_runs_are_never_removed` trigger | `tests/integration/test_prune_store.py::test_a_prune_run_is_never_removed` | the row cannot be deleted | `Failed: DID NOT RAISE sqlite3.IntegrityError` |
| S15 | `service.py`, `run_service` | start the prune thread only when a notifier is given | `tests/integration/test_service_prune.py::test_the_prune_job_runs_without_a_notifier` | the job runs before Stage 4 | `AssertionError: the prune job recorded no run within 10 seconds` |
| S16 | `service.py`, `_prunes` | let the store error out of the thread | `tests/integration/test_service_prune.py::test_a_prune_job_that_cannot_start_leaves_the_api_serving_and_says_nothing` | a dead job is silent | `assert ([True], [<class 'docket.store.StoreError'>]) == ([True], [])` |
| S17 | `views.py`, `prune_lines` | always write `links` and `retry keys` | `tests/unit/test_pruning.py::test_the_summary_line_counts_what_went[one-each]` | `1 link and 1 retry key` | `assert ['Pruned 1 links and 1 retry keys.'] == ['Pruned 1 link and 1 retry key.']` |
| S18 | `cli.py`, `prune` | print only the first line of `prune_lines` | `tests/e2e/test_cli_prune.py::test_prune_names_a_task_it_had_to_skip_and_prunes_the_rest` | the skipped line is printed too | the stdout ends after `retry key.` |
| S19 | `pruning.py`, `prune` | record the run under `now.date()` (the UTC day) instead of `home_day(now, zone)` | `tests/integration/test_pruning_run.py::test_the_run_is_recorded_with_the_home_day_and_the_counts` | the home day owns the run | `assert PruneResult(day=date(2026, 12, 22), ...) == PruneResult(day=date(2026, 12, 21), ...)` |

## 4. Probe

Run `.venv/bin/python docs/verification/probe-05i.py` from the repository root. It is a given file: do not edit it. Every line must end in `ok`; the last line must be `FAILURES 0`. A stop at the probe's own `assert` lines, before its self-check prints `ok`, is the probe's fault: report it under "For the architect", not as a finding. It touches no network, Keychain or real data folder.

The probe plants stored state in a throwaway data folder through real child processes (`python -I -c`, so nothing from `tests/` is imported) and reads the real `docket prune` back from its own stdout, with the real clock: a task ended two years ago loses exactly its link and its key while the task row, its audit rows and every other table stay; a task ended last week keeps everything; an open task of the same age keeps everything; the database refuses, from a plain `sqlite3` connection, to delete a task, an audit row and a prune run, and accepts no second row for one day; a second `docket prune` on the same day prunes a newly ended task and leaves one summed row; and a corrupt `updated_at` makes the command name that task on its `Skipped tasks:` line while still pruning the other and exiting 0. Its `oracle` check first proves the probe's own line reader on text the app never produced.

## 5. Searches

Each prints nothing, except Q9, Q9b, Q10 and Q11. A match is a finding against the rule it names.

| # | Rule | Command |
|---|---|---|
| Q1 | no network code | `git grep --untracked -n -E 'import (socket\|ssl\|http\|urllib\|requests\|httpx)([^A-Za-z_]\|$)\|from (socket\|ssl\|http\|urllib\|requests\|httpx)([^A-Za-z_]\|$)' -- src` |
| Q2 | no output outside the CLI | `git grep --untracked -n -E 'print\(\|logging\|logger\|warnings\.warn' -- src ':!src/docket/cli.py'` |
| Q3 | time read only in clock.py, through the module | `git grep --untracked -n -E 'datetime\.now\|datetime\.utcnow\|date\.today\|time\.time\(\|from docket\.(clock\|ids) import' -- src ':!src/docket/clock.py'` |
| Q4 | no coverage or lint exclusions in this phase's modules | `git grep --untracked -n -E 'pragma: no cover\|noqa' -- src/docket/pruning.py src/docket/_store_prunes.py src/docket/store.py src/docket/schema.py src/docket/domain.py src/docket/_store_tasks.py src/docket/_store_keys.py src/docket/_store_links.py src/docket/service.py src/docket/views.py src/docket/cli.py` |
| Q5 | the pruner decides only: no notifier, no connection, no thread or signal of its own | `git grep --untracked -n -E 'notifier\|Notifier\|sqlite3\|connect\(\|threading\|signal' -- src/docket/pruning.py` |
| Q6 | nothing else is ever deleted or rewritten | `git grep --untracked -n -E 'DELETE FROM (tasks\|audit_log\|reminders\|posts\|post_reminders\|digests\|digest_tasks\|loop_status)\|VACUUM\|DROP TABLE\|ALTER TABLE' -- src` |
| Q7 | no setting, no core change, no reminder change | `git grep --untracked -n -E 'DOCKET_PRUNE\|PRUNE_AFTER\|prune' -- src/docket/config.py src/docket/core.py src/docket/reminders.py src/docket/problems.py` |
| Q8 | a prune writes no audit row | `git grep --untracked -n -E 'audit\|INSERT INTO audit_log' -- src/docket/pruning.py src/docket/_store_prunes.py` |
| Q9 | the clock is still read once per command | `git grep --untracked -c 'clock.now()' -- src/docket/cli.py` prints `src/docket/cli.py:4` |
| Q9b | the pass takes its instant from the caller | `git grep --untracked -c 'clock.now()' -- src/docket/pruning.py` prints `src/docket/pruning.py:1` |
| Q10 | the only deletes are the two the phase adds | `git grep --untracked -n -E 'DELETE FROM' -- src/docket` prints exactly three lines: `schema.py:143` (`sqlite_sequence`, migration 3), one `DELETE FROM request_keys` in `_store_keys.py` and one `DELETE FROM links` in `_store_links.py` |
| Q11 | the wait belongs to the job | `git grep --untracked -n 'PRUNE_SECONDS' -- src/docket` prints exactly two lines, both in `src/docket/pruning.py` |

(In the table, `\|` is a `|` in the command.)

## 6. Reasonable variations

These are correct even though the spec does not spell them out:

- Building `PruneResult` from a list of per-task counts, a running total, or one helper per task, as long as the counts, the order of `skipped` and the recorded row are right.
- `cutoff` written as `now - timedelta(days=domain.PRUNE_AFTER_DAYS)` or through a `timedelta` constant in `pruning`, as long as no second copy of 365 exists.
- `home_day` implemented with `astimezone(ZoneInfo(zone)).date()` or by reusing the same expression `reminders.digest_slot` uses; calling `digest_slot` itself is also fine, as long as no digest row is written and the time of day plays no part.
- `ended_task_ids` returning a tuple built in the Store from rows a `SELECT ... WHERE state IN (?, ?)` returned, with the marks built from `domain.ENDED_STATES` as `_store_digests.claim_digest` builds its own.
- `record_prune` written as one `INSERT ... ON CONFLICT (day) DO UPDATE SET` or as a read followed by an insert or update in the same transaction, as long as one day is one row, the counts add and `at` moves.
- Keeping `Pruned` and `PruneRun` next to the other store records in any position in the file, and `prune_lines` rendering with a format string, a match statement or an if-chain.
- The prune thread started before or after the loop thread, and `_prunes` sharing a private helper with `_loop`, as long as both still open their own store in their own thread and drop their own exceptions.
- Private helpers inside the Scope modules, and extra behaviour tests in `*_more.py` files.
- A `1 1` numstat for `tests/integration/test_store_safety_coverage.py`: its marker lives inside `pytest.param(3, marks=...)`, so removing it changes a line rather than deleting one. The spec's Corrections require exactly that, so it is neither a finding nor a deviation, even if the coder's progress entry still lists it as one (record it under `Approved deviations`).
- The coder's progress entry having been updated in place after the stop, with no `Stopped:` line left: that is the corrected run, not a missing report. Only a `Stopped:` line that is still there means a stopped coder.

## 7. Verdict

Write `docs/reviews/phase-05i-daily-pruning.md` in the form `docs/phase-conventions.md` gives (`# Review: Phase 5i`), then run `.venv/bin/python scripts/check_reports.py --phase 5i`; it must print `Reports OK.`
