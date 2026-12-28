# Verification guide: Phase 4d (snoozing a task's reminders)

Read `docs/phases/phase-04d-snooze-reminders.md` first; its numbered requirements are the acceptance criteria, cited below as `AC-1` to `AC-13`. Judge code by what it does, not by how it is written (`docs/phase-conventions.md`, "For the verifier").

## 1. Coder ran

Check `docs/progress.md` holds exactly one `## Phase 4d:` entry and read it before anything else. If its first `Follow-ups` line starts with `Stopped:`, write the FAIL report that `docs/phase-conventions.md` prescribes for a stopped coder and stop there.

Stop with FAIL ("the baseline is not committed") if `git ls-files --error-unmatch docs/phases/phase-04d-snooze-reminders.md tests/integration/test_snoozing.py tests/integration/test_mcp_snooze.py docs/verification/probe-04d.py` fails: the diff gates can only be judged against a committed spec and given files. If the coder's work is already committed (a commit after the spec's, and a clean tree), judge every `git diff HEAD` gate against the spec's commit instead (`git log --diff-filter=A --format=%h -1 -- docs/phases/phase-04d-snooze-reminders.md`), and the `git status --short` gate with `git diff <that commit> --name-status`.

## 2. Gates

Run each from the repository root, in this order: `.venv/bin/python scripts/accept.py --phase 4d --guide` runs them and the searches, one line each. Given test count: **58** — the 55 committed with the spec plus the three of the spec's `## Corrections` item 2, which replace the two spot checks that did not bite and carry no marker. The spec's counts were derived by arithmetic from N = 2302 (Phase 4c's review, line 4), not by running pytest: in G1 and G2 judge the **sum**, and treat a different split with the right sum as a note, not a finding. Unlike 4c, none of this phase's re-pins adds a parametrize case, and both new given files are collected by the Start command, so the Start line's `passed + xfailed` (2357) was the count G1 and G2 first reached; with Corrections item 2's three tests the floor is 2360.

| # | Command | Must show |
|---|---|---|
| G1 | `.venv/bin/python -m pytest --no-cov -q` | at least 2360 passed, 0 failed, 0 xfailed (all 40 markers are gone, so the 5 re-pinned tests and the 58 given tests pass) |
| G2 | `.venv/bin/python scripts/check.py --first core` | last line `All checks passed.`; summary lists `tests (core): passed`; at least 2360 passed (N 2302 + 55 given + the 3 of Corrections item 2), 0 failed, 0 skipped, 0 xfailed; no warnings summary; every line of the `Sections:` table shows 0 failed |
| G3 | `.venv/bin/python -m pytest tests/integration/test_snoozing.py tests/integration/test_mcp_snooze.py --no-cov -q` | `58 passed` |
| G4 | `.venv/bin/python -m coverage report --include=src/docket/core.py,src/docket/writes.py,src/docket/views.py,src/docket/domain.py,src/docket/store.py,src/docket/_store_reminders.py,src/docket/mcp_server/server.py --fail-under=100`, right after G2 on the data it left | exit 0, `TOTAL` at `100%`. A `pragma: no cover` or `noqa` anywhere in those files is a finding (AC-12) |
| G5 | `.venv/bin/python docs/verification/probe-04d.py` | every line ends in `ok`; last line `FAILURES 0` |
| G6 | `grep -c "^## Phase 4d: " docs/progress.md` | `1` |
| G7 | `.venv/bin/python scripts/check_reports.py --phase 4d` | `Reports OK.` |
| G8 | `.venv/bin/python -m pip list --format=freeze \| wc -l` | the same count as before (52 when Phase 5g measured it): no package added |
| G9 | `git diff HEAD --stat --` the spec's "must not change" list (probes 04a, 04b, 04c, 05g; `tests/fakes.py`, `support.py`, `conftest.py`, `sections.toml`, `mcp_cases.py`, `notifier_cases.py`, `test_refusal_sentences.py`, `test_mcp_server.py`, `test_mcp_writes.py`, `test_import_direction.py`, `test_claiming_sends.py`, `test_send_lookups.py`; `docs/reviews`, `AGENTS.md`, `docs/decisions.md`, `docs/roadmap.md`, `pyproject.toml`, `scripts/check.py`, `scripts/critical_modules.txt`; `schema.py`, `config.py`, `problems.py`, `reads.py`, `sends.py`, `reminders.py`, `reminder_plan.py`, `cli.py`, `mcp_http.py`, `service.py`, `web.py`, `intake.py`, `deadlines.py`, `parsing.py`) | no output |
| G10 | `git diff HEAD --numstat -- docs/architecture.md` | `2	2`. Read the diff in full: only the snooze bullet and the snooze row of the tool table may appear, with AC-11's exact text. Any other changed line in that file is a finding |
| G11 | `git diff HEAD --numstat -- src/docket/views.py` | `1	0`, and the added line is the `"invalid_snooze"` entry of `_REFUSALS` (AC-2) |
| G12 | `git diff HEAD --numstat -- tests/integration/test_snoozing.py tests/integration/test_mcp_snooze.py` | `42	29` and `0	6` for those files, in that order. Read each diff: the deletions must be marker lines only, and the 42 insertions must be exactly the architect's three tests of Corrections item 2 (`test_a_reminder_exactly_at_the_target_is_not_counted_as_replaced`, `test_a_snooze_to_the_one_reminder_ahead_of_it_changes_nothing`, `test_a_snooze_at_a_later_clock_still_moves_no_task_row`). A coder-written test in this file is a finding |
| G13 | `git diff HEAD --numstat -- tests/integration/test_mcp_outbox.py tests/integration/test_mcp_http.py tests/integration/test_mcp_edits.py tests/integration/test_mcp_claims.py` | `0	1`, `0	2`, `0	1`, `0	1` for those files, in that order. The `MARK_4D` constants stay; only the decorator lines go |
| G14 | `git status --short` | only the Scope table's paths (7 under `src/`, `docs/architecture.md`, 6 test files, `docs/progress.md`) |

## 3. Spot checks

One line each, in a copy of the module outside the repository (`scripts/spot_check.py` does the copying, the run and the restore). Run the deciding test with `-q --tb=line` and confirm it fails with the "Broken" value. Tests named without a file are in `tests/integration/test_snoozing.py`.

| # | Module | One-line change | Deciding test | Correct | Broken |
|---|---|---|---|---|---|
| S1 | `domain.py` | `SNOOZE_MINUTES_MIN = 5` → `= 6` | `test_the_bounds_are_five_minutes_and_a_day_and_live_in_the_domain` | `(5, 1440)` | `assert (6, 1440) == (5, 1440)` |
| S2 | `domain.py` | `SNOOZE_MINUTES_MAX = 1440` → `= 720` | the same test | `(5, 1440)` | `assert (5, 720) == (5, 1440)` |
| S3 | `core.py` | the in-memory row filter at `core.py:417`, `fire_at < target` → `fire_at <= target` | `test_a_reminder_exactly_at_the_target_is_not_counted_as_replaced`, and `test_a_snooze_to_the_one_reminder_ahead_of_it_changes_nothing` | a `before` planted at +120; `changed` false for the 60-minute snooze | the planted row is a `due`; and `assert True is False` for the second test |
| S4 | `core.py` | the replacement's kind: take the **first** voided row's kind instead of the last | `test_the_replacement_keeps_the_kind_of_the_last_reminder_it_replaced` | `("late", +200)` first | `("before", +200)` |
| S5 | `core.py` | insert one row → re-plan the task (`_persist_plan(store, task, at)`) | `test_a_snooze_voids_the_reminders_due_before_it_and_plans_one` | the nine rows the test lists | a whole fresh plan, with a second `due` and seven more `late` rows |
| S6 | `core.py` | `store.void_reminders(task_id, at=at, before=target)` → drop `before=target` | `test_the_reminders_after_the_snooze_are_left_exactly_as_they_were` | the five later rows unchanged | every one of them carries a `voided_at` |
| S7 | `core.py` | the lower bound `timedelta(minutes=SNOOZE_MINUTES_MIN) <= target - at` → `<` | `test_the_shortest_delay_the_domain_allows_is_accepted` | `changed` true | `WriteRefused: invalid_snooze` |
| S8 | `core.py` | the upper bound `target - at <= timedelta(minutes=SNOOZE_MINUTES_MAX)` → `<` | `test_a_whole_day_is_accepted_and_quiets_every_reminder` | `changed` true | `WriteRefused: invalid_snooze` |
| S9 | `core.py` | move the bounds check above the `store.request_key` lookup | `test_a_replay_is_honoured_after_the_instant_has_passed` | `changed` false | `WriteRefused: invalid_snooze` |
| S10 | `core.py` | add `store.append_audit(task_id, at=at, action="deadline", actor="agent", before={}, after={})` | `test_a_snooze_moves_no_deadline_no_work_time_and_writes_no_audit_row` | `[("create", "owner")]` | a second row, `("deadline", "agent")` |
| S11 | `core.py` | add `store.update_task(task_id, at=at)` before the rows change | `test_a_snooze_at_a_later_clock_still_moves_no_task_row` | the stored task equal to what it was, `updated_at` still `NOW` | `updated_at` has moved to `NOW + 10` |
| S12 | `core.py` | `_check_snooze` drops the `tzinfo is UTC` test, keeping only `isinstance(wait, datetime)` | `test_the_core_call_refuses_a_wait_that_is_not_minutes_or_a_utc_instant[a-naive-instant]` | `CoreError: invalid_snooze` | `TypeError: can't subtract offset-naive and offset-aware datetimes` |
| S13 | `core.py` | read `clock.now()` a second time where the target is resolved | `test_a_snooze_reads_the_clock_once` | `1` | `assert 2 == 1` |
| S14 | `writes.py` | the exactly-one rule `(minutes is None) == (until is None)` → `minutes is None and until is None` | `test_exactly_one_of_minutes_and_an_instant_is_required[both]` | `WriteRefused: invalid_snooze` | no refusal: the snooze is accepted on `minutes` |
| S15 | `writes.py` | `parse_snooze` lets `parse_deadline`'s refusal through instead of re-raising | `test_an_instant_that_is_not_the_deadline_shape_is_refused[no-such-day]` | `invalid_snooze` | `assert 'invalid_deadline' == 'invalid_snooze'` |
| S16 | `writes.py` | drop `"until"` from the `request` dict | `test_the_same_key_with_a_different_request_is_refused` | the second `until` is `key_reused` | no refusal: the two instants compare equal and it replays |
| S17 | `mcp_server/server.py` | register `snooze_task` with the read-only `hints` instead of `changes` | `test_mcp_snooze.py::test_it_lists_the_thirteen_tools_with_snooze_task` | `(False, False, True, False)` | `(True, False, True, False)` |
| S18 | `mcp_server/server.py` | change one word of `INSTRUCTIONS` | the same test, and `test_mcp_edits.py::test_it_lists_the_two_edit_tools_with_the_write_hints` | the exact string of AC-10 | the changed string |
| S19 | `_store_reminders.py` | the new clause `AND fire_at < ?` → `AND fire_at > ?` | `test_a_snooze_voids_the_reminders_due_before_it_and_plans_one` | the nine rows the test lists | the later rows are voided and the early one survives |
| S20 | `views.py` | delete the `"invalid_snooze"` entry from `_REFUSALS` | `tests/unit/test_refusal_sentences.py::test_every_core_code_has_a_sentence` | `missing == []` | `assert ['invalid_snooze'] == []` |

**S3 and S11 were rewritten on 2026-12-28** (the spec's `## Corrections`, item 2): as first written, both mutations passed. S3 pointed at a test that reads the voided rows back from the store, which the in-memory filter does not decide, and S11 pointed at a test whose clock is frozen at one instant, so a rewritten `updated_at` was identical. Their deciding tests are now the three the correction added, and a verifier who finds either mutation surviving should check it is running the new rows, not the old ones. S3 and S19 are the two rows that pin the strictly-earlier rule at the two places it is written — the Python list in `core.py` and the SQL in `_store_reminders.py`, which is why one mutation each is needed; S6 is the one that pins that a snooze is a partial quiet and not a reset; S9 pins the one ordering decision the architect made against the simpler reading (bounds after the key lookup, so a replay survives its own instant); S20 is decided by a test of Phase 6c, not by a given test of this phase, which is the point: the new code must keep an older promise. If a row's mutation does **not** fail its deciding test, that is a finding against the spec, not against the coder: say so in `For the architect`.

## 4. Probe

`docs/verification/probe-04d.py` starts `docket run` three times as a real child process with real uvicorn, a throwaway `HOME` and data folder, an in-memory keychain and two free ports, in UTC. **Each child creates two tasks through its own store before it starts the service**, both with the same deadline two hours ahead, and prints that deadline on its first line. The deadlines are deliberately in the future: the loop's first pass then has nothing due, queues nothing, and the only thing that moves a reminder is the snooze. Every expected instant is computed from the printed deadline, not from the wall clock.

- **A snooze by minutes.** The nine planted rows read back as the planner's plan. `snooze_task` with `minutes: 90` answers `changed` true with the task's `deadline`, `work`, `state`, `updated_at` and `title` unchanged; the store then holds ten rows for that task, of which exactly one is voided — the `before` an hour ahead of the deadline — the eight later rows are byte for byte as they were, and the one new row is a `before`, unsent, within two minutes of the deadline minus thirty. The same call with the same `request_key` answers `changed` false and moves nothing, `audit_log` holds only the two `create` rows, and `get_task` shows nine reminders and the same deadline. Then a clean SIGTERM with exit 0, empty stderr and the three expected lines.
- **A snooze until an instant.** `snooze_task` with `until` naming the minute of the deadline plus an hour answers `changed` true; exactly the first three rows are voided (the row at +60 is never earlier than that minute), the one new row is a `late` at **exactly** that instant, and the other task's reminders have not moved. Five refusals then come back by code — `invalid_snooze` for both arguments, for neither and for four minutes, `unknown_task` for `t99`, `key_reused` for a different delay under a used key — and no reminder moved. Then a clean SIGINT.
- **A snooze without the token.** With a wrong bearer token and with none, the call answers **401**, both tasks' reminders are untouched and `request_keys` is empty, so a refused call stored nothing. Then a clean SIGTERM.

`--oracle-only` runs the probe's own helper checks (`first_data`, `coded`, `minute_of`, `within`) without starting a child. A failure reading `served nothing on port ...` means the service did not start, not that the probe was impatient.

## 5. Searches

Each must print nothing. They are the spec's "Searches" block, Q1 to Q13 in that order. Q6 and Q13 are the spec's 2026-12-28 correction (its `## Corrections`, item 1): the first version of Q6 also searched `docs/architecture.md` for `DOCKET_SNOOZE`, which requirement 11's own mandated sentence contains, so the two contradicted each other and the coder stopped. Requirement 11 did not change; the search did.

| # | What it proves | Command |
|---|---|---|
| Q1 | no outbound client is imported | `git grep --untracked -n -E 'import (socket\|ssl\|http\|urllib\|requests\|httpx)([^A-Za-z_]\|$)\|from (socket\|ssl\|http\|urllib\|requests\|httpx)([^A-Za-z_]\|$)' -- src` |
| Q2 | no print, log or warning outside the CLI | `git grep --untracked -n -E 'print\(\|logging\|logger\|warnings\.warn' -- src ':!src/docket/cli.py'` |
| Q3 | time comes only from `clock` | `git grep --untracked -n -E 'datetime\.now\|datetime\.utcnow\|date\.today\|time\.time\(\|from docket\.(clock\|ids) import' -- src ':!src/docket/clock.py'` |
| Q4 | no coverage or lint escape | `git grep --untracked -n -E 'pragma: no cover\|noqa' --` the seven touched modules |
| Q5 | no import hidden in a function | `git grep --untracked -n -E '^[[:space:]]+(from\|import) docket' --` the seven touched modules |
| Q6 | no snooze setting exists in the code | `git grep --untracked -n -E 'DOCKET_SNOOZE\|snooze_minutes' -- src` |
| Q7 | the bounds are read only by core | `git grep --untracked -n -E 'SNOOZE_MINUTES_(MIN\|MAX)' -- src ':!src/docket/domain.py' ':!src/docket/core.py'` |
| Q8 | no migration and no schema change | `git grep --untracked -n -E 'ALTER TABLE\|CREATE TABLE\|MIGRATION_9\|SCHEMA_VERSION =' -- src ':!src/docket/schema.py'` |
| Q9 | no new kind, action, problem code or setting | `git grep --untracked -n -E '"snooze"\|snooze' -- src/docket/schema.py src/docket/domain.py src/docket/problems.py src/docket/config.py` |
| Q10 | the thin layers write no audit row and re-plan nothing | `git grep --untracked -n -E 'ids\.new_id\|append_audit\|update_task\|_persist_plan\|plan_reminders' -- src/docket/writes.py src/docket/mcp_server/server.py` |
| Q11 | only core and the store touch reminder rows | `git grep --untracked -n -E 'void_reminders\|insert_reminders' -- src ':!src/docket/core.py' ':!src/docket/store.py' ':!src/docket/_store_reminders.py'` |
| Q12 | no chat-service text survives | `git grep --untracked -n -E 'Discord\|discord' -- src` |
| Q13 | no stale snooze claim survives in the architecture note | `git grep --untracked -n -E 'moves only the next reminder\|moves the next reminder only' -- docs/architecture.md` |

Q6 is case-sensitive on purpose: the new `SNOOZE_MINUTES_MIN` and `SNOOZE_MINUTES_MAX` must not match it, while a `DOCKET_SNOOZE_MINUTES` setting or a `settings.snooze_minutes` field would. It searches `src` only, and must not be widened to `docs/architecture.md`: requirement 11's text names `DOCKET_SNOOZE_MINUTES` precisely to say that no such setting exists. Q13 covers the document instead, on the two stale phrases the phase exists to remove — if either is still there, requirement 11 was not applied, and G10's diff says where. Q9 relies on the same thing: the two new constants are upper-case, so a lower-case `"snooze"` in the schema, the domain's action or kind tuples, the problem codes or the settings means something was added that the owner ruled out. Q7 is the one that pins "one rule, one pair of constants": a second copy of 5 or 1440 in `writes.py`, a description or the store would read them from outside `core`.

## 6. Reasonable variations

Not findings on their own:

- whether `parse_snooze` answers `int | datetime` or a small frozen value object, as long as `core` receives one resolved value and the refusal codes hold;
- `type(minutes) is int` versus `isinstance(minutes, int)`: a `True` or `False` given as minutes is refused either way, as 1 or 0 minutes, both under the lower bound, so the choice is not observable;
- the private helper names in `core.py`, and whether the target is resolved inline or in a helper;
- whether `before` reaches `_store_reminders.void_reminders` as a keyword or a positional argument, and the exact SQL text, as long as the clause is `fire_at < ?` and appears only when a `before` is given;
- the order of the two new constants in `domain.py`, and the exact wording of the `_REFUSALS` sentence, as long as it starts upper-case, ends in a full stop and names no value;
- the parameter order of the tool after `id` and `request_key`, and whether `until.model_dump()` is taken in the handler or in a helper;
- extra tests in `tests/integration/test_snoozing_more.py`;
- a progress entry that reports the Start split as a deviation, if `passed + xfailed` is 2357 with 0 failed.

Findings, however reasonable they look: a snooze that moves a deadline, a work time, a state or `updated_at`; an audit row, a new column, table, migration, reminder kind, audit action, problem code or setting; a second transaction or a second clock read; re-planning the task instead of inserting exactly one row; voiding a row at or after the target, or one already sent; a refusal code outside `invalid_client`, `invalid_key`, `invalid_snooze`, `key_reused`, `unknown_task` and `task_ended`; a key minted with `ids.new_id`; any change to the digest, the loop or the five send tools; a new pydantic model or `ToolAnnotations` object; and any edit to a given file other than removing its markers.

## 7. Verdict

PASS only when every gate shows what it must, every spot check fails as its row says, the probe ends `FAILURES 0`, every search is silent, and each of AC-1 to AC-13 has a named test or probe line behind it. Write the report to `docs/reviews/phase-04d-snooze-reminders.md` in the form `docs/phase-conventions.md` gives, one `AC-n` row per requirement, then run `.venv/bin/python scripts/check_reports.py --phase 4d`.
