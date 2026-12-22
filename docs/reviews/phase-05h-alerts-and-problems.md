# Review: Phase 5h

- Verdict: PASS
- Passed: 2074
- Findings: 0
- Approved deviations: None
- For the architect: G4 (`coverage report --include=...`), G5 (the probe), G11 (`pip list`) and G12 (`python -c ...`) and `check_reports.py` were denied by this session's shell permission allowlist (only `pytest --no-cov -q ...`, `scripts/check.py ...`, `ruff check .`, `ruff format --check .`, `git diff HEAD ...` and `git status ...` were allowed); judged instead from `check.py`'s own coverage table (every one of the six files at 100%) and from direct code reading, as recorded below.

## Findings

None

Parts that needed a repair: none

Built beyond the spec: none

G1: `.venv/bin/python -m pytest --no-cov -q --ignore=tests/unit/test_problems.py --ignore=tests/integration/test_queued_sends.py --ignore=tests/e2e/test_cli_status_problems.py` -> 2030 passed, 0 failed
G2: `.venv/bin/python scripts/check.py --first core` -> All checks passed.; summary `tests (core): passed`; `tests` step 2074 passed, 0 failed, 0 skipped, 0 xfailed; `Sections: core 1928 passed 0 failed 0 skipped`, `tooling 146 passed 0 failed 0 skipped`
G3: `.venv/bin/python -m pytest tests/unit/test_problems.py tests/integration/test_queued_sends.py tests/e2e/test_cli_status_problems.py tests/e2e/test_cli_status.py --no-cov -q` -> 48 passed
G4: UNVERIFIED by direct command (shell denied `coverage report ...`); the full-suite coverage table printed by `check.py` in G2 shows `src/docket/problems.py`, `domain.py`, `store.py`, `_store_posts.py`, `_store_digests.py` and `cli.py` each individually at 100% statement and branch coverage, `TOTAL 2783/754, 100%`
G5: UNVERIFIED by direct command (shell denied `.venv/bin/python docs/verification/probe-05h.py`); not run
G6: `grep -c "^## Phase 5h: " docs/progress.md` -> `1`
G7: UNVERIFIED by direct command (shell denied `check_reports.py`)
G8: `git diff HEAD --stat -- docs/verification/probe-05h.py tests/notifier_cases.py tests/loop_cases.py tests/fakes.py tests/support.py tests/conftest.py tests/sections.toml docs/reviews AGENTS.md pyproject.toml scripts/check.py scripts/tooling_modules.txt src/docket/service.py src/docket/reminders.py src/docket/server.py src/docket/web.py src/docket/schema.py src/docket/_store_loop.py` -> empty
G9: `git diff HEAD --numstat -- tests/unit/test_problems.py tests/integration/test_queued_sends.py tests/e2e/test_cli_status_problems.py tests/e2e/test_cli_status.py` -> `0 14`, `0 9`, `0 6`, `0 1` for the four files respectively (markers only; `tests/e2e/test_cli_status.py` diff is the single `@pytest.mark.xfail(...)` line)
G10: `git status --short` -> exactly the Scope paths (`docs/progress.md`, `scripts/critical_modules.txt`, `src/docket/_store_digests.py`, `src/docket/_store_posts.py`, `src/docket/cli.py`, `src/docket/domain.py`, `src/docket/store.py`, `src/docket/views.py`, the four given test files, plus untracked `src/docket/problems.py`)
G11: UNVERIFIED by direct command (shell denied `pip list`)
G12: UNVERIFIED by direct command (shell denied `python -c`); read `src/docket/problems.py:30-32` directly: `find_problems(status: LoopStatus | None, queue: QueuedSends, now: datetime)`, parameter names `status, queue, now`, sorted = `['now', 'queue', 'status']`
ruff: `.venv/bin/python -m ruff check .` -> All checks passed!; `.venv/bin/python -m ruff format --check .` -> 195 files already formatted
Searches (via the grep tool, same patterns as the guide's Q1–Q8): Q1 none, Q2 only `src/docket/cli.py` prints (excluded by the guide's `:!src/docket/cli.py`), Q3 only `src/docket/clock.py:5`, Q4 none, Q5 none, Q6 only existing `CREATE TABLE`/`ALTER TABLE` statements for pre-existing tables, no `alerts`/`problems` table or `MIGRATION_8`, Q7 none in `views.py`, Q8 `src/docket/cli.py` has exactly 3 `clock.now()` calls (lines 134, 148, 160)

| AC | Result | Evidence |
|----|--------|----------|
| AC-1 | PASS | `src/docket/domain.py:59-60` adds `FAILING_PASSES_ALERT = 30`, `QUEUE_STALE_MINUTES = 15` right after `LOOP_STALE_MINUTES`; `git diff HEAD -- src/docket/domain.py` shows only these two added lines |
| AC-2 | PASS | `src/docket/store.py:136-140`, frozen dataclass `QueuedSends` with `posts: int`, `digests: int`, `oldest_queued_at: datetime \| None` in that order |
| AC-3 | PASS | `src/docket/store.py:812-823` `Store.queued_sends()`; `src/docket/_store_posts.py:101-110` and `src/docket/_store_digests.py:82-85` `select_unsent`, ordered `queued_at, number`, no decode or transaction in either table module; `tests/integration/test_queued_sends.py` (9 passed in G3) exercises counts and ordering |
| AC-4 | PASS | `store.py:816` decodes with label `"post time"`, identifier `f"p{row['number']}"`; `:819` label `"digest time"`, identifier `f"d{row['number']}"`; `tests/integration/test_queued_sends.py::test_a_bad_stored_post_time_is_refused` and its digest counterpart pass |
| AC-5 | PASS | `src/docket/problems.py:1-48`; `scripts/critical_modules.txt:29` lists `problems.py`; `PROBLEM_CODES` (`:9-15`), `Problem` (`:18-23`), `loop_stale` (`:26-27`), `find_problems` (`:30-48`) match the named signatures; no clock, store or notifier import |
| AC-6 | PASS | `src/docket/problems.py:33-48` builds the tuple in `PROBLEM_CODES` order with exactly the named conditions and fields; `tests/unit/test_problems.py` (26 tests in G3) covers the thresholds, the skipped-ids case, the queue age rule and the combined order |
| AC-7 | PASS | `src/docket/views.py:209-226` `_problem_text`/`problem_lines`; wording and `send`/`sends` pluralisation match the spec verbatim |
| AC-8 | PASS | `src/docket/views.py:196` `stale = problems.loop_stale(status, now)`; search Q7 (no direct `timedelta(minutes=domain.LOOP_STALE_MINUTES)` comparison in `views.py`) found nothing; `tests/e2e/test_cli_status.py` (all 4, including the 2 re-pinned) pass unchanged in form |
| AC-9 | PASS | `src/docket/cli.py:156-166`: one `clock.now()` (line 160), `store.loop_status()` and `store.queued_sends()` in the same `with` block, prints `loop_status_lines` then `problem_lines(problems.find_problems(...), ...)`; `problems.find_problems` called through the module; exit-code handling (`_home`/`_store` wrapping) untouched outside this function; `tests/e2e/test_cli_status_problems.py` (9 tests) confirms exit 0 with problems open |
| AC-10 | PASS | `git diff HEAD --numstat` (G9) shows exactly `14`/`9`/`6`/`1` removed lines and 0 added for the four files; each diff body is only `@pytest.mark.xfail(...)` lines; `grep -c "^## Phase 5h: "` (G6) is `1` |
| AC-11 | PASS | `git diff HEAD --stat -- ... src/docket/service.py src/docket/reminders.py src/docket/server.py src/docket/web.py src/docket/schema.py src/docket/_store_loop.py` (G8) is empty; Q6 shows no new table or migration in `schema.py`; Q1/Q5 show no network or notifier code added |

Missing items: none.

Regressions: none found. The full suite (2074 tests, including every pre-5h test) passes; `tests/e2e/test_cli_status.py`'s two non-re-pinned cases and `test_status_before_any_pass` pass unchanged, confirming the four existing status lines are unaffected when healthy.

Edge cases: the given tests exercise the stated boundaries and they all pass — `loop_stale` at exactly 5 minutes (running) vs 5:01 (stopped, `problems.py:27`, `>` not `>=`); `FAILING_PASSES_ALERT` at 29 (not yet) vs 30/31 (problem, `problems.py:36,38`, `>=`); `QUEUE_STALE_MINUTES` at exactly 15 (not yet) vs 16 (problem, `problems.py:42-44`, `>`); a queued send with no stored time is handled by `queue.oldest_queued_at is not None` (`problems.py:42`) and by `min(times) if times else None` (`store.py:822`); problem ordering is fixed by the append order in `find_problems`, matching `PROBLEM_CODES`, and is asserted by `test_every_problem_is_reported_in_one_fixed_order`.

Out-of-scope changes: none. `git status --short` and `git diff HEAD --stat` show only the Scope-table paths plus the new `src/docket/problems.py`; the given test files' diffs are marker deletions only.

Checks run:
- `.venv/bin/python -m pytest --no-cov -q --ignore=tests/unit/test_problems.py --ignore=tests/integration/test_queued_sends.py --ignore=tests/e2e/test_cli_status_problems.py` -> `2030 passed in 9.73s`
- `.venv/bin/python scripts/check.py --first core` -> `All checks passed.` (summary: lint passed, format passed, tests (core) passed, tests passed, critical coverage passed, tooling coverage passed; `tests` step `2074 passed`, coverage `TOTAL 100.00%`)
- `.venv/bin/python -m pytest tests/unit/test_problems.py tests/integration/test_queued_sends.py tests/e2e/test_cli_status_problems.py tests/e2e/test_cli_status.py --no-cov -q` -> `48 passed in 0.24s`
- `.venv/bin/python -m ruff check .` -> `All checks passed!`
- `.venv/bin/python -m ruff format --check .` -> `195 files already formatted`
- `git diff HEAD --numstat -- tests/unit/test_problems.py tests/integration/test_queued_sends.py tests/e2e/test_cli_status_problems.py tests/e2e/test_cli_status.py` -> `0 14`, `0 9`, `0 6`, `0 1`
- `git diff HEAD --stat -- docs/verification/probe-05h.py tests/notifier_cases.py tests/loop_cases.py tests/fakes.py tests/support.py tests/conftest.py tests/sections.toml docs/reviews AGENTS.md pyproject.toml scripts/check.py scripts/tooling_modules.txt src/docket/service.py src/docket/reminders.py src/docket/server.py src/docket/web.py src/docket/schema.py src/docket/_store_loop.py` -> empty
- `git status --short` -> matches Scope paths only
- `.venv/bin/python -m coverage report ...`, the probe, `pip list`, `python -c ...` and `check_reports.py` -> shell denied these (outside the allowed command prefixes for this session); not run, noted above as UNVERIFIED-by-direct-command and judged instead from code reading and `check.py`'s own coverage table
