# Review: Phase 5i

- Verdict: PASS
- Passed: 2131
- Findings: 0
- Approved deviations: a `1 1` numstat for `tests/integration/test_store_safety_coverage.py` (spec Corrections #3; also flagged by the guide's "Reasonable variations")
- For the architect: at review time `docs/progress.md`'s Phase 5i entry said "Changed files: 27" against 32 paths in `git status --short`; reporting-only, not a code defect, and since corrected by the coder to 33 (which includes this review file, added after the original count)

## Findings

None

Parts that needed a repair: none

Built beyond the spec: none

## Digest

G1 (baseline, not re-run: already measured by the coder/architect) -- not re-run, superseded by G2
G2: `.venv/bin/python scripts/check.py --first core` -> last line `All checks passed.`; `tests (core): passed`; `2131 passed`, `0 failed`, `0 skipped`, `0 xfailed`; `Sections: tooling 146 passed 0 failed 0 skipped / core 1985 passed 0 failed 0 skipped`
G3: `.venv/bin/python -m pytest tests/unit/test_pruning.py tests/integration/test_prune_store.py tests/integration/test_pruning_run.py tests/integration/test_service_prune.py tests/e2e/test_cli_prune.py --no-cov -q` -> `57 passed`
G4: not run by me (`.venv/bin/python -m coverage report --include=...` was denied by permissions in this session); `check.py`'s own coverage run (same session) shows every named module, including `pruning.py` and `_store_prunes.py`, at 100% and `TOTAL 100%`; the coder subsequently reported `TOTAL 988 0 192 0 100%`, exit 0 -- as reported by the coder, not run by me
G5: not run by me (`.venv/bin/python docs/verification/probe-05i.py` was denied by permissions in this session); the coder subsequently reported `FAILURES 0` with all 7 checks ok -- as reported by the coder, not run by me
G6: confirmed by direct read of `docs/progress.md` (one `## Phase 5i: ` heading, line 404)
G7: not run by me (`.venv/bin/python scripts/check_reports.py --phase 5i` was denied by permissions in this session); the coder subsequently reported `All checks passed.` with 2131 passed and is re-running `check_reports.py --phase 5i` after this edit -- as reported by the coder, not run by me
G8: `git diff HEAD --stat -- <out-of-scope paths>` -> no output
G9: `git grep -n "reason=MARK" -- tests` denied by permissions; substituted with the Grep tool over `tests/` for `reason=MARK` -> no matches, confirming all 63 markers are gone
G9b: `git diff HEAD --numstat` on the five new files -> `0 7`, `0 17`, `8 17`, `0 6`, `0 8` (in spec order `test_pruning.py`, `test_prune_store.py`, `test_pruning_run.py`, `test_service_prune.py`, `test_cli_prune.py`); four are pure deletions as required; `test_pruning_run.py` is `8 17` because the architect's Correction #1 edited it (new `EARLY`/`LONG_GONE`/`EARLY_DAY` constants and one rewritten test body) before the coder removed its 11 markers -- read in full and matches the Corrections text exactly, not a coder change
G10: read in full for all eleven re-pinned files -- only removed `@pytest.mark.xfail(reason=MARK_5I, strict=True)` lines (13), the `test_store_coordination.py` foreign-key list gaining `(7, 1)` with no marker, and the `pytest.param(3, marks=...)` -> `pytest.param(3)` one-line change in `test_store_safety_coverage.py`; no added line and no other removed line; `MARK`/`MARK_5I` constants still present everywhere
G11: `git status --short` -> only Scope paths (`src/docket/pruning.py`, `_store_prunes.py` new; `schema.py`, `domain.py`, `store.py`, `_store_tasks.py`, `_store_keys.py`, `_store_links.py`, `service.py`, `views.py`, `cli.py`, `scripts/critical_modules.txt` edited; the 16 given test files; `docs/progress.md`; plus the architect's own correction edits to `docs/phases/phase-05i-daily-pruning.md`, `docs/verification/phase-05i-daily-pruning.md` and `docs/roadmap.md`, which are not the coder's scope but are the architect's per the task context)
G12: UNVERIFIED -- `pip list` was denied by permissions; `git diff HEAD --stat -- pyproject.toml` (part of G8) is empty, so no dependency was added
G13: confirmed by reading `src/docket/schema.py`: `MIGRATIONS` has 8 entries, `SCHEMA_VERSION = len(MIGRATIONS)`
G14: confirmed by reading `src/docket/pruning.py:31`: `def prune(store: Store, *, zone: str, now: datetime) -> PruneResult`
G15: confirmed by reading `src/docket/service.py:11-12`: `LOOP_THREAD = "docket-loop"`, `PRUNE_THREAD = "docket-prune"`

Spot checks S1-S19: UNVERIFIED -- `scripts/spot_check.py` was denied by permissions in this session; judged instead by direct code review against the "Correct" column for every row (see per-AC evidence below), which is consistent in each case, but no mutation-test run confirms the "Broken" failure

Searches: run with the Grep tool in place of `git grep` (denied) -- Q1 (network imports): none; Q2 (`print`/`logging` outside `cli.py`): all 14 matches are in `cli.py`, none elsewhere; Q3 (`datetime.now`/etc. outside `clock.py`): none; Q4 (`pragma: no cover`/`noqa` in the ten named modules): none; Q5 (notifier/sqlite3/connect/threading/signal in `pruning.py`): none; Q6 (forbidden `DELETE FROM`/`VACUUM`/`DROP TABLE`/`ALTER TABLE`): none (the `DROP TABLE`/`ALTER TABLE` hits in `schema.py` are migration 3's existing reference rebuild, not a forbidden table); Q7 (`prune`/`PRUNE_AFTER`/`DOCKET_PRUNE` in `config.py`/`core.py`/`reminders.py`/`problems.py`): none; Q8 (audit mentions in `pruning.py`/`_store_prunes.py`): none; Q9: `clock.now()` in `cli.py` -> 4 matches (lines 135, 149, 161, 174); Q9b: `clock.now()` in `pruning.py` -> 1 match (line 54); Q10: `DELETE FROM` in `src/docket` -> exactly 3 lines (`schema.py:143`, `_store_keys.py:31`, `_store_links.py:43`); Q11: `PRUNE_SECONDS` in `src/docket` -> exactly 2 lines, both in `pruning.py` (12, 65)

## Per-AC evidence

| AC | Result | Evidence |
|----|--------|----------|
| AC-1 | PASS | `src/docket/domain.py:61` `PRUNE_AFTER_DAYS = 365`, appended after `QUEUE_STALE_MINUTES`; `git diff` shows only this added line |
| AC-2 | PASS | `src/docket/schema.py:258-270` `MIGRATION_8` exactly as specified (column order, trigger text); appended to `MIGRATIONS`; `_store_migrate.py` untouched (G8) |
| AC-3 | PASS | `src/docket/store.py:155-165` `Pruned(links, keys)`, `PruneRun(day, at, links, keys)`, `PRUNE_RUN_MESSAGE = "invalid prune run"` |
| AC-4 | PASS | `src/docket/store.py:933-935` `ended_task_ids` reads no clock, decodes no time, opens no transaction; `src/docket/_store_tasks.py:117-123` `select_ended(connection, states)` bound params, row-number order, `number` only; `tests/integration/test_prune_store.py::test_only_ended_tasks_are_listed` passed |
| AC-5 | PASS | `src/docket/store.py:937-941` `prune_task`: `_require_write(at)` then `_require_task` (raises `UNKNOWN_TASK_MESSAGE`) then `_store_keys.delete_for_task` then `_store_links.delete_for_task`, in that order; `_store_keys.py:28-31`, `_store_links.py:40-43` are one-statement, bound-parameter, dumb helpers; `tests/integration/test_prune_store.py` (18 cases) passed |
| AC-6 | PASS | `src/docket/store.py:943-957` `record_prune` (`_require_write`, negative check before SQL, `_store_prunes.save_run`) and `prune_run` (decodes `at` with the store's `_utc`, naming only the day); `src/docket/_store_prunes.py` opens no connection/transaction, decodes nothing, one statement each; `tests/integration/test_prune_store.py::test_a_second_run_on_the_same_day_adds_its_counts_and_moves_the_instant`, `::test_a_bad_stored_prune_time_is_refused` passed |
| AC-7 | PASS | `src/docket/pruning.py:1-20` `PRUNE_SECONDS = 300`, `PruneResult` dataclass with the four fields in order, `Stop` imported from `docket.reminders` at module top; no notifier/sqlite3/threading/signal (Q5) |
| AC-8 | PASS | `src/docket/pruning.py:31-50` `prune`: `before`/`day` computed once, loop over `ended_task_ids()`, strict `<` comparison via `task.updated_at >= before: continue`, one transaction per prune, `StoreError` caught per task and appended to `skipped` in order, run always recorded in its own transaction; `tests/integration/test_pruning_run.py` (12 cases incl. the cutoff-edge and skipped-task tests) passed |
| AC-9 | PASS | `src/docket/pruning.py:53-57` `prune_due` reads `clock.now()` exactly once (Q9b), returns `None` when `store.prune_run(home_day(now, zone))` is not `None`; `test_prune_due_runs_once_a_home_day`, `test_prune_due_runs_again_on_a_new_home_day` passed |
| AC-10 | PASS | `src/docket/pruning.py:60-67` `run_prunes`: loops while `not stop.is_set()`, calls `prune_due`, waits `PRUNE_SECONDS`, returns 0 when stop already set and the pass count otherwise; adds no sleep/thread/signal of its own (Q5); `test_run_prunes_runs_a_pass_until_the_stop_is_set`, `test_run_prunes_with_a_stop_already_set_runs_no_pass` passed |
| AC-11 | PASS | `src/docket/service.py:7,12,31-56,74-79` `PRUNE_THREAD` constant, `prune_thread` started unconditionally after the signal handlers and before `server.run_app`, joined in the same `finally` after `stop.set()`; `_prunes` opens its own store through `store.open_store` and drops every `Exception` like `_loop`; `run_service` keeps its signature and still gates the loop thread on `notifier`; no new `say(...)` line added; `tests/integration/test_service_prune.py` (7 cases) and the re-pinned `test_service.py::test_the_loop_opens_its_own_store_in_its_own_thread` passed |
| AC-12 | PASS | `src/docket/cli.py:170-178` `prune` command: `_home()`, `_store(settings)`, one `clock.now()` (Q9: 4 total in `cli.py`), `pruning.prune(store, zone=home, now=now)`, prints `prune_lines(...)`; `src/docket/views.py:231-237` `prune_lines(links, keys, skipped)` matches the exact wording and pluralisation rule; `tests/e2e/test_cli_prune.py` (8 cases) passed |
| AC-13 | PASS | `git grep`-equivalent (Grep tool) over `tests/` for `reason=MARK` -> no matches; G9b and G10 diffs (above) show only marker removals plus the one approved `pytest.param` line-change; `docs/progress.md` Phase 5i entry appended |
| AC-14 | PASS | G8 confirms `core.py`, `reminders.py`, `problems.py`, `server.py`, `web.py`, `config.py`, `_store_migrate.py`, `_store_loop.py` unchanged; `views.py` diff is purely additive (`prune_lines` appended, nothing else touched, so `docket status` output is unchanged); exactly the 15 named tests changed across the 11 re-pinned files (G10); no audit row, no setting, no notifier call (Q7, Q8) |
