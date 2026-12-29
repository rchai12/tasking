# Verifying Phase 7a: The calendar queue

Spec: `docs/phases/phase-07a-calendar-queue.md`. Read it first; this guide only says how to check
it. Phase 7a is the place Stage 7 keeps its work and the half of the stage that cannot reach
Google: migration 9, six store methods, and the stage's vocabulary in `docket.domain`. The pure
planner was moved to 7b by the owner on 2026-12-29, so **a `src/docket/calendar_plan.py` in the
diff is a finding, not a bonus**. Much of the risk here is in what must not appear, so the searches
matter as much as the gates.

N = 2364, the total of Phase 4e's review (`docs/reviews/phase-04e-hermes-wording.md:4`). Given test
count: **64 cases** — 45 new (all in `tests/integration/test_calendar_queue.py`, 20 functions) and
19 re-pinned from schema version 8 to 9 across eleven files. Of those, **55 cases in 32 marked
sites** were committed with the spec, and **nine are Corrections item 2's**, added by the architect
on 2026-12-28 after the code existed and therefore **unmarked on purpose**: a strict `xfail` on a
test that passes would XPASS and fail the suite. The Start line is the committed one,
`2345 passed, 55 xfailed` (2364 − 19), which the coder confirmed; the finished phase must reach at
least **2409 passed** (2364 + 45) with 0 xfailed.

Read the spec's **Corrections** section before anything else. It approves the coder's three
deviations (the folded ordering check, the malformed task id handled in SQL, an unused helper
removed), adds the nine cases that pin what those changes left unpinned, and records that the
probe's `Store(str)` defect was the architect's.

## 1. Coder ran

From the `## Phase 7a:` entry in `docs/progress.md`, confirm: the Start line
(`2345 passed, 55 xfailed`), `scripts/check.py` ending `All checks passed.` with its counts, and the
changed files. Six paths plus the twelve given test files is the whole phase, and exactly one of
those paths is a new module (`src/docket/_store_calendar.py`). If the entry lists
`src/docket/calendar_plan.py`, `pyproject.toml`, `src/docket/core.py` or anything under `docs/`
other than `docs/progress.md`, that is a finding before you run anything.

The entry's Deviations list should carry the three the spec's Corrections item 1 approves, and its
Tests line should read `2345 -> 2409 (given 64)` after the corrections' re-run. Three of the four
deviations recorded on 2026-12-28 are approved; the fourth line of that list is the Start-line
confirmation, which is not a deviation at all. Treat a **new**, unapproved deviation as a finding.

## 2. Gates

Run each from the repository root. These are the spec's twelve Acceptance rows in order, as G1 to
G8 and G10 to G13, with one gate of this guide's own inserted as G9.

| # | Command | Must show |
| --- | --- | --- |
| G1 | `.venv/bin/python -m pytest --no-cov -q` | at least `2409 passed`, 0 failed, 0 skipped, 0 xfailed: all 32 marked sites are gone |
| G2 | `.venv/bin/python scripts/check.py --first core` | last line `All checks passed.`; `tests (core): passed`; at least 2409 passed (N 2364 + 45 new given cases), 0 failed, 0 skipped, 0 xfailed; no warnings summary; every line of the `Sections:` table shows 0 failed |
| G3 | `.venv/bin/python -m pytest tests/integration/test_calendar_queue.py --no-cov -q` | `45 passed` |
| G4 | `.venv/bin/python -c "from docket import schema; print(len(schema.MIGRATIONS), schema.SCHEMA_VERSION)"` | `9 9` |
| G5 | `.venv/bin/python -m coverage report --show-missing` | `TOTAL` at `100%`, 0 missing and 0 partial branches, with `src/docket/_store_calendar.py` present and at 100% |
| G6 | `git diff HEAD --name-only -- src scripts tests` | exactly `scripts/critical_modules.txt`, `src/docket/domain.py`, `src/docket/schema.py`, `src/docket/store.py` and the twelve given test files, and nothing else. No `src/docket/calendar_plan.py`, no `tests/unit/test_calendar_plan.py`. Scoped to `src scripts tests` because Stage 4's documents are still uncommitted in this tree |
| G7 | `git status --porcelain -- src scripts tests` | the same paths, plus exactly one untracked line, `?? src/docket/_store_calendar.py`. A new module never shows in `git diff HEAD`, so G6 alone cannot see it |
| G8 | `git diff HEAD --numstat -- tests` | twelve rows: four `0\t2`, six `0\t1`, `1\t1` for `test_store_safety_coverage.py`, and `tests/integration/test_calendar_queue.py` with **17 deletions** plus Corrections item 2's insertions. Read every diff: each deletion is an `@pytest.mark.xfail(...)` line, the `1\t1` insertion is `    [pytest.param(3), 99],`, and every inserted line in `test_calendar_queue.py` belongs to the three named tests, their three parametrize cases or the one comment above them |
| G9 | `git diff HEAD -- src/docket/schema.py` | only an appended `MIGRATION_9` and its entry in `MIGRATIONS`. **No line of migrations 1 to 8 may appear as changed**; a shipped migration edited is a finding whatever the tests say |
| G10 | `.venv/bin/python docs/verification/probe-07a.py` | two `ok` lines, last line `FAILURES 0` |
| G11 | `.venv/bin/python -m ruff format --check .` | nothing to reformat |
| G12 | `.venv/bin/python scripts/check_reports.py --phase 7a` | `Reports OK.` |
| G13 | `.venv/bin/python -m pip list \| wc -l` | the same number as before the phase: no dependency was added |

G5 is the gate most likely to catch real sloppiness here: a refusal branch nobody reaches, or a
`# pragma: no cover` smuggled in. G9 is the gate that protects every database that already exists.
G6 and G7 are the gates that protect the trim, and G7 is the only one that can see the new module
at all.

## 3. Spot checks

Apply each mutation to the finished code, run the deciding test, see the "Broken" value, revert.
Every one of these must fail; a surviving mutation is a defect in this guide, not in the coder's
work. Every deciding test lives in `tests/integration/test_calendar_queue.py`.

| # | Module | Change | Deciding test | Correct | Broken |
| --- | --- | --- | --- | --- | --- |
| S1 | `store.py` | superseding sets `queued_at = at` instead of keeping the stored one | `test_queueing_again_supersedes_the_row_and_keeps_its_id_event_and_first_queued_at` | `queued_at` is `T0` | it is `LATER`, so a stuck write would look young |
| S2 | `store.py` | superseding takes the new `event_id` instead of keeping the stored one | the same test | `event_id` is `EVENT` | it is `OTHER`, and a patch would address an event that was never created |
| S3 | `store.py` | `fail_calendar_write` matches with `claimed_at = ?` instead of `claimed_at IS ?` | `test_claiming_takes_what_is_due_and_leaves_what_is_not` | `["c1"]` | the unclaimed row never moved its `next_try_at`, so the claim takes `["c1", "c2"]` |
| S4 | `store.py` | claiming uses `next_try_at < at` instead of `<=` | `test_a_claim_holds_until_it_goes_stale` | the second claim returns `[]` | the first claim took nothing, so the second one takes `c1` |
| S5 | `store.py` | settling an insert deletes the link instead of writing it | `test_settling_an_insert_removes_the_row_and_records_what_was_written` | one link, with the written title and day | no link, and the next pass would create a second event |
| S6 | `store.py` | settling leaves the queue row in place | `test_settling_a_delete_removes_the_row_and_the_link` | `calendar_writes()` is `[]` | the row is still queued and would be sent again |
| S7 | `store.py` | `fail_calendar_write` resolves the id before calling `_require_write` | `test_every_calendar_write_needs_a_transaction[fail]` | `a write needs a transaction` | `unknown calendar write`, and the match fails |
| S8 | `_store_calendar.py` | `upsert_link` drops its `ON CONFLICT (task, kind) DO UPDATE`, so settling a patch inserts instead of replacing | `test_settling_a_patch_rewrites_the_one_link` | one link, now timed | `sqlite3.IntegrityError` from `PRIMARY KEY (task, kind)` |
| S9 | `store.py` | `_ROW_ID` keeps `[tlrpd]`, so `c1` does not parse | `test_settling_an_insert_removes_the_row_and_records_what_was_written` | the row settles | `unknown calendar write` for a row that exists |
| S10 | `store.py` | `_calendar_shape_ok` drops `if has_day == has_times: return False` | `test_a_calendar_write_that_breaks_a_rule_is_refused[both]` | `StoreError`, `invalid calendar write` | the row reaches SQL and `sqlite3.IntegrityError` escapes instead |
| S11 | `store.py` | `_calendar_shape_ok` drops `end_at <= start_at` from its compound condition | `test_a_calendar_write_that_breaks_a_rule_is_refused[backwards]` | `StoreError`, `invalid calendar write` | an event that ends before it starts is queued |
| S12 | `store.py` | the `_utc` label is `stored time`, not `calendar time` | `test_a_bad_stored_calendar_time_is_refused` | `invalid stored calendar time` | the message does not match |
| S13 | `domain.py` | `valid_event_id` checks only the length | `test_a_calendar_write_that_breaks_a_rule_is_refused[upper-event]` | refused, `invalid event id` | accepted, and Google would refuse the id later |
| S14 | `store.py` | `calendar_writes` falls back to `select_queue_all` when `_row_number` gives None | `test_reading_a_task_that_is_not_there_gives_nothing[bad]` | `[]` | another task's queued row comes back for the id `x` |
| S15 | `_store_calendar.py` | `fail_queue` drops `AND claimed_at IS ?` | `test_failing_with_a_claim_that_does_not_match_changes_nothing` | nothing moves: `(0, T0, T0)` | the row is released and counted, `(1, None, LATER)` |
| S16 | `schema.py` | drop `UNIQUE (task, kind)` from `calendar_queue` | `test_the_two_tables_refuse_a_row_that_breaks_their_own_rules` | the second raw insert raises | it succeeds, and two rows for one desired event survive |

S1 and S2 are the two halves of "superseded in place": the row must keep its identity and its age
while its content changes. S3 and S4 are the two edges of the claim, and both are easy to get
subtly wrong in SQL. S10, S11 and S16 exist because the invariant is enforced twice, in Python and
in the table, deliberately: the `CHECK` is what stops a later phase writing a half-shaped row, and
S16 is the only check that reaches it, since the implementation supersedes by select-then-update
rather than by `ON CONFLICT` and would survive a missing `UNIQUE` otherwise.

## 4. Probe

`.venv/bin/python docs/verification/probe-07a.py`, run from the repository root, must print two
`ok` lines and end with `FAILURES 0`.

A probe earns its place even in a phase with no network, because the thing most worth checking from
outside pytest is the migration: the probe builds a database, fills it through the public store API,
puts it back to version 8 by dropping the two new tables and resetting `PRAGMA user_version`, then
reopens it and proves that migration 9 runs again, restores both tables and leaves every existing
row untouched. Its second child drives one queue row through its whole life (queued, superseded,
claimed, failed, claimed again, settled) and reads the resulting link back. Both run in a temporary
folder, in a child process, with no network, no Keychain and no real data. The planner child that
the first version of this guide described went to 7b with the planner.

The probe was corrected on 2026-12-28 (spec, Corrections item 3): it passed `sys.argv[2]` to
`Store(...)` as a bare `str`, and `Store.__init__` takes a `pathlib.Path`. Both children now wrap
it, as probes 05b, 05d, 05e and 05f do. **This is a re-run, not a re-implementation**: no `src/`
file is involved, so if G10 still fails, the fault is the probe's or the architect's, not the
coder's. Read its last lines before judging: a `FAIL` line names the check and the value it saw.

## 5. Searches

Each must print nothing. They are the spec's "Searches" block, Q1 to Q9 in that order.

| # | What it proves | Command |
| --- | --- | --- |
| Q1 | every given marker is gone, and Corrections item 2's tests carry none | `git grep --untracked -n -F 'xfail' -- tests` |
| Q2 | no outbound HTTP arrived before 7c | `git grep --untracked -n -E 'httpx\|requests\|urllib\|http\.client' -- src` |
| Q3 | the planner stayed in 7b | `git grep --untracked -n -E 'calendar_plan\|DesiredEvent\|plan_events\|plan_operations\|DONE_PREFIX' -- src scripts tests` |
| Q4 | the SQL module names no vendor and no secret | `git grep --untracked -n -i -E 'google\|oauth\|token' -- src/docket/_store_calendar.py` |
| Q5 | no timezone arithmetic, no clock, no id in the SQL module | `git grep --untracked -n -E 'astimezone\|ZoneInfo\|clock\.now\|ids\.new_id' -- src/docket/_store_calendar.py` |
| Q6 | the phase adds no setting | `git grep --untracked -n -F 'DOCKET_' -- src/docket/_store_calendar.py` |
| Q7 | no coverage was waived | `git grep --untracked -n -F 'pragma: no cover' -- src` |
| Q8 | no chat-service text | `git grep --untracked -n -E 'Discord\|discord' -- src` |
| Q9 | no retired client | `git grep --untracked -n -i conductor -- src` |

Q3 is the trim's gate in search form, and it is the one to run first: it covers the module, the
tooling list and the tests at once. Q2 prints nothing today as well, since `src/` has no outbound
HTTP client at all, which is exactly the boundary this phase must not cross. Q4 to Q6 are scoped to
the new SQL module alone on purpose, since `store.py` legitimately uses `sqlite3` and the planner's
zone arithmetic will legitimately appear in 7b. None of these forbids the word `calendar`, which
the new module and the new tables obviously carry.

## 6. Reasonable variations

Accept these.

- Where the two new tables' SQL lives inside `_store_calendar.py`, how its functions are named, and
  whether the upsert is written as `INSERT ... ON CONFLICT` or as a read followed by an update, as
  long as the row keeps its number, its event id and its first `queued_at`.
- Extra private helpers in `store.py` for the shape check, or one shared helper for both tables'
  row-to-dataclass conversion.
- Whether `calendar_links` is read with one query or two, and whether `calendar_writes` and
  `calendar_links` share a row-to-dataclass helper.
- Keeping or deleting the spent `MARK` constant in `tests/integration/test_calendar_queue.py` and
  `MARK_7A` in `tests/integration/test_store_safety_coverage.py`. The spec asks for them to stay.
- A docstring on the new module and on each new method, in the house style.
- `domain.DEADLINE_EVENT_MINUTES` having no caller in `src/` yet. It is 7b's, pinned here by
  `test_the_names`, and a constant costs no coverage.
- The three shapes the spec's Corrections item 1 approves, which the implementation already has:
  the ordering test inside the compound condition at `src/docket/store.py:296-300`, the malformed
  task id answered by `WHERE task = ?` with a None parameter through `select_queue_all` and
  `select_queue_for_task`, and no `select_link` helper. Do not ask for them to be unwound.

Not acceptable: an edited shipped migration, a new dependency, a new setting, a change to
`docket.core`, a `# pragma: no cover`, any part of the planner (a module, a `DesiredEvent`, a
`Done: ` prefix or a date worked out from an instant), or a calendar row that carries anything
about a task beyond its title and times.

## 7. Verdict

PASS requires: G1 to G13 as written, all sixteen spot checks biting, the probe at `FAILURES 0`, all
nine searches silent, and the diff confined to the Scope table. Record the passed count from G2 in
the review's head, one row per requirement AC-1 to AC-9 with `file:line` evidence, and note for the
owner that the roadmap's 7a entry still says "specified" until this review passes. Record the three
Corrections item 1 shapes under "Approved deviations" rather than as findings.
