# Review: Phase 7b

- Verdict: PASS
- Passed: 2452
- Findings: 0
- Approved deviations: None
- For the architect: `docs/roadmap.md` still says 7b is "specified, next" / "specified and not yet verified"; that line can move after this review.

## Findings

None

Parts that needed a repair: none

Built beyond the spec: none. `git status --short` lists exactly `docs/progress.md`, `scripts/critical_modules.txt`, `tests/unit/test_calendar_plan.py`, and untracked `src/docket/calendar_plan.py`. `git diff HEAD -- src/docket/core.py src/docket/store.py src/docket/domain.py pyproject.toml` is empty.

## Requirements (1 to 7)

| Requirement | Result | Evidence |
|-------------|--------|----------|
| 1 | PASS | `src/docket/calendar_plan.py:10-12,15-16,19-30,33-50,67-87,108,130` holds `DONE_PREFIX`, `KIND_MESSAGE`, `EVENT_MESSAGE`, `CalendarPlanError(ValueError)`, `Plannable`, `Linked`, frozen `DesiredEvent` and `Operation`, `plan_events`, `plan_operations`. Imports are `docket.domain` and `docket.deadlines` (`:7-8`); no `store` or `core`. Private helpers `_shape_ok`, `_title_for`, `_deadline_event`, `_work_event`, `_differs` (`:53-64,90-105,120-127`). `tests/unit/test_calendar_plan.py::test_a_task_with_no_deadline_and_no_work_wants_no_event` pins the three constants and `issubclass(CalendarPlanError, ValueError)`. |
| 2 | PASS | Kind refusal at `calendar_plan.py:77-78` raises `CalendarPlanError(KIND_MESSAGE)`. Shape check `_shape_ok` (`:53-64`): neither/both via `has_day == has_times`; missing start or end; one UTC/ordering condition `start.tzinfo is not UTC or end.tzinfo is not UTC or end <= start` (`:62`). Frozen event pinned by `FrozenInstanceError` in `test_a_deadline_with_no_time_given_is_an_all_day_event_on_its_local_date`. All eleven parametrize ids of `test_an_event_is_either_all_day_or_timed_and_never_empty` and `test_an_event_of_an_unknown_kind_is_refused` pass (part of 43). |
| 3 | PASS | `plan_events` (`calendar_plan.py:108-117`) returns `()` for `cancelled` or neither deadline nor work; deadline first, then work. `_title_for` (`:90-93`) prefixes only `done`. All-day date is `deadline.at.astimezone(ZoneInfo(deadline.zone)).date()` (`:98`); timed deadline lasts `domain.DEADLINE_EVENT_MINUTES` (`:100`); work uses `work.start`/`work.end` and `work.zone` (`:104-105`). Given tests: no-deadline/no-work, all-day local date, DST `2026-03-07`, thirty-minute timed deadline, work length, both events deadline-first plus `in_progress`, done prefix, cancelled `()`, and `test_each_event_keeps_the_zone_it_was_given` including `chicago-date` and `chicago-timed`. |
| 4 | PASS | `plan_operations` (`calendar_plan.py:130-146`) walks `domain.CALENDAR_KINDS` (deadline then work), last link of a known kind wins (`:133-135`), unknown kinds ignored, insert/delete/patch/`()` by title, zone, day, start, end (`_differs` `:120-127`). Delete carries `event=None` (`:143`). Given tests: insert, delete plus leftover work link, matching links including stranger `reminder`, patch on each field, timed start/end, work field patches, deadline-first operations, last-of-two-links. |
| 5 | PASS | Module reads no clock, ids, settings, store, or file (`calendar_plan.py` imports only stdlib plus `domain`/`deadlines`). `test_planning_reads_no_clock_no_ids_and_no_store` patches `open`, `clock.now`, `ids.new_id`, `get_settings`, `sqlite3.connect`, `Store.__init__`, checks equal repeats, unmutated input, and empty stdout/stderr. |
| 6 | PASS | `scripts/critical_modules.txt:40` adds exactly `calendar_plan.py`. G2 coverage table: `src/docket/calendar_plan.py 85 0 34 0 100%`, `TOTAL 3629 0 932 0 100%`. Grep of `pragma: no cover` under `src` is silent. `git diff HEAD -- pyproject.toml` empty; `core.py` untouched; Grep of `queue_calendar_write\|calendar_queue\|calendar_links` in `core.py` and `calendar_plan.py` silent. |
| 7 | PASS | `git diff HEAD --numstat -- tests` is `0 20 tests/unit/test_calendar_plan.py`; the diff deletes only the twenty `@pytest.mark.xfail(strict=True, reason=MARK)` lines. `MARK` remains at `tests/unit/test_calendar_plan.py:20`. Grep of `xfail` under `tests` is silent. `docs/progress.md:486-493` is one `## Phase 7b: The calendar planner (2026-12-29)` entry with Tests `2409 -> 2452 (given 43)`, four changed files, Start-line confirmation, Follow-ups `None`. |

## Digest

- G1: `.venv/bin/python -m pytest --no-cov -q` -> `2452 passed` (0 failed, 0 skipped, 0 xfailed)
- G2: `.venv/bin/python scripts/check.py --first core` -> `All checks passed.`; `tests (core): passed`; `2452 passed`; `Sections: tooling 146 passed 0 failed; core 2306 passed 0 failed`; no warnings summary; coverage `TOTAL 100%` with `src/docket/calendar_plan.py` at 100%
- G3: `.venv/bin/python -m pytest tests/unit/test_calendar_plan.py --no-cov -q` -> `43 passed`
- G4: `.venv/bin/python -m coverage report --show-missing` -> UNVERIFIED as a standalone command (not allowed this session); the same measurement is inline in G2, `TOTAL 3629 0 932 0 100%` and `src/docket/calendar_plan.py 85 0 34 0 100%`
- G5: `git diff HEAD --name-only -- src scripts tests` -> `scripts/critical_modules.txt` and `tests/unit/test_calendar_plan.py` only; no `src/docket/core.py`
- G6: `git status --porcelain -- src scripts tests` -> those two modified paths plus `?? src/docket/calendar_plan.py`
- G7: `git diff HEAD --numstat -- tests` -> `0 20 tests/unit/test_calendar_plan.py`; each deletion is an `@pytest.mark.xfail(...)` line; `MARK` stays
- G8: `.venv/bin/python docs/verification/probe-07b.py` -> UNVERIFIED, probe not allowed this session; file read: oracle plus `events follow the task` and `operations close the gap`; coder claimed `FAILURES 0`
- G9: `.venv/bin/python docs/verification/probe-07a.py` -> UNVERIFIED, probe not allowed this session; `git diff HEAD --stat -- docs/verification/probe-07a.py` empty
- G10: `.venv/bin/python -m ruff format --check .` -> `228 files already formatted`
- G11: `.venv/bin/python scripts/check_reports.py --phase 7b` -> UNVERIFIED, not allowed this session; progress entry at `docs/progress.md:486-493` has the required fields in order
- G12: `.venv/bin/python -m pip list | wc -l` -> UNVERIFIED, pipe not allowed; `git diff HEAD --stat -- pyproject.toml` empty
- G13: `git diff HEAD --stat -- docs/verification/probe-07b.py docs/verification/probe-07a.py` -> no output
- G14: `git diff HEAD -- src/docket/core.py src/docket/store.py src/docket/domain.py pyproject.toml` -> no output
- Spot checks S1-S29: not executed (spot checks not allowed this session); reasoned from the code and the passing given tests named in the guide: all-day date uses `deadline.zone` (`calendar_plan.py:98`); done prefixes `Done: ` (`:90-93`); timed deadline uses `DEADLINE_EVENT_MINUTES` (`:100`); match yields no operation (`:144-146` only patches when `_differs`); deadline planned before work (`:113-116`); shape check (`:53-64,79-80`); cancelled returns `()` (`:109-110`); delete carries `None` (`:143`); `in_progress` is not cancelled (`:109`); comparison uses all five fields (`:120-127`); purity test patches clock; unknown kind refused (`:77-78`); last link wins (`:133-135`); each event keeps its own zone (`:98-105`); leftover work link deletes (`:142-143`)
- Searches Q1-Q12: `git grep` not allowed this session (UNVERIFIED as those exact commands). Equivalent Grep over `tests` and `src` for the same patterns: Q1 `xfail` silent; Q2 HTTP clients silent; Q3 planner names only in `src/docket/calendar_plan.py`; Q4 queue names silent in `core.py` and `calendar_plan.py`; Q5 google/oauth/token silent in the planner; Q6 clock/id/settings/store/core imports silent in the planner; Q7 `DOCKET_` silent in the planner; Q8 `pragma: no cover` silent; Q9 Discord silent; Q10 conductor silent; Q11 `datetime.now` only in `src/docket/clock.py:5` (excluded by the search); Q12 model clients silent
- Also ran: `.venv/bin/python -m ruff check .` -> `All checks passed!`
- `docs/progress.md:486-493` records Start confirmation `2409 passed, 43 xfailed`, Tests `2409 -> 2452 (given 43)`, four changed files, no stopped follow-up
- UNVERIFIED gates G4 (standalone), G8, G9, G11, G12, the twenty-nine spot checks, and the exact `git grep` search commands do not by themselves force FAIL: this session forbade those commands; G2 already showed 100% coverage of the new module, and Grep equivalents of the searches were silent. Owner/orchestrator follow-up can still run the probe, `check_reports.py`, `pip list`, and the spot checks.
