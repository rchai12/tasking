# Verifying Phase 7a: The calendar queue

Spec: `docs/phases/phase-07a-calendar-queue.md`. Read it first; this guide only says how to check
it. Phase 7a is the place Stage 7 keeps its work and the half of the stage that cannot reach
Google: migration 9, six store methods, and the stage's vocabulary in `docket.domain`. The pure
planner was moved to 7b by the owner on 2026-12-29, so **a `src/docket/calendar_plan.py` in the
diff is a finding, not a bonus**. Much of the risk here is in what must not appear, so the searches
matter as much as the gates.

N = 2364, the total of Phase 4e's review (`docs/reviews/phase-04e-hermes-wording.md:4`). Given test
count: **55 cases** in 32 marked sites, 36 of them new (all in
`tests/integration/test_calendar_queue.py`, 17 functions) and 19 re-pinned from schema version 8 to
9 across eleven files. The Start line is therefore `2345 passed, 55 xfailed` (2364 − 19), and the
finished phase must reach at least **2400 passed** (2364 + 36) with 0 xfailed.

## 1. Coder ran

From the `## Phase 7a:` entry in `docs/progress.md`, confirm: the Start line
(`2345 passed, 55 xfailed`), `scripts/check.py` ending `All checks passed.` with its counts, and the
changed files. Six paths plus the twelve given test files is the whole phase, and exactly one of
those paths is a new module (`src/docket/_store_calendar.py`). If the entry lists
`src/docket/calendar_plan.py`, `pyproject.toml`, `src/docket/core.py` or anything under `docs/`
other than `docs/progress.md`, that is a finding before you run anything.

## 2. Gates

Run each from the repository root. These are the spec's eleven Acceptance rows in order, as G1 to
G7 and G9 to G12, with one gate of this guide's own inserted as G8.

| # | Command | Must show |
| --- | --- | --- |
| G1 | `.venv/bin/python -m pytest --no-cov -q` | at least `2400 passed`, 0 failed, 0 skipped, 0 xfailed: all 32 marked sites are gone |
| G2 | `.venv/bin/python scripts/check.py --first core` | last line `All checks passed.`; `tests (core): passed`; at least 2400 passed (N 2364 + 36 new given tests), 0 failed, 0 skipped, 0 xfailed; no warnings summary; every line of the `Sections:` table shows 0 failed |
| G3 | `.venv/bin/python -m pytest tests/integration/test_calendar_queue.py --no-cov -q` | `36 passed` |
| G4 | `.venv/bin/python -c "from docket import schema; print(len(schema.MIGRATIONS), schema.SCHEMA_VERSION)"` | `9 9` |
| G5 | `.venv/bin/python -m coverage report --show-missing` | `TOTAL` at `100%`, 0 missing and 0 partial branches, with `src/docket/_store_calendar.py` present and at 100% |
| G6 | `git diff HEAD --name-only` | exactly the six paths of the spec's Scope table plus the twelve given test files, and nothing else. No `src/docket/calendar_plan.py`, no `tests/unit/test_calendar_plan.py` |
| G7 | `git diff HEAD --numstat -- tests` | the twelve rows the spec's Acceptance table lists: `0\t17`, four `0\t2`, six `0\t1`, and `1\t1` for `test_store_safety_coverage.py`. Read every diff: each deletion is an `@pytest.mark.xfail(...)` line, and the one insertion is `    [pytest.param(3), 99],` |
| G8 | `git diff HEAD -- src/docket/schema.py` | only an appended `MIGRATION_9` and its entry in `MIGRATIONS`. **No line of migrations 1 to 8 may appear as changed**; a shipped migration edited is a finding whatever the tests say |
| G9 | `.venv/bin/python docs/verification/probe-07a.py` | two `ok` lines, last line `FAILURES 0` |
| G10 | `.venv/bin/python -m ruff format --check .` | nothing to reformat |
| G11 | `.venv/bin/python scripts/check_reports.py --phase 7a` | `Reports OK.` |
| G12 | `.venv/bin/python -m pip list \| wc -l` | the same number as before the phase: no dependency was added |

G5 is the gate most likely to catch real sloppiness here: a refusal branch nobody reaches, or a
`# pragma: no cover` smuggled in. G8 is the gate that protects every database that already exists.
G6 is the gate that protects the trim.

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
| S8 | `store.py` | settling a patch inserts a second link instead of replacing the one | `test_settling_a_patch_rewrites_the_one_link` | one link, now timed | two links, and the unpacking raises |
| S9 | `store.py` | `_ROW_ID` keeps `[tlrpd]`, so `c1` does not parse | `test_settling_an_insert_removes_the_row_and_records_what_was_written` | the row settles | `unknown calendar write` for a row that exists |
| S10 | `store.py` | the shape check drops "exactly one of `day` and the pair" | `test_a_calendar_write_that_breaks_a_rule_is_refused[both]` | `StoreError`, `invalid calendar write` | the row reaches SQL and `sqlite3.IntegrityError` escapes instead |
| S11 | `store.py` | the `_utc` label is `stored time`, not `calendar time` | `test_a_bad_stored_calendar_time_is_refused` | `invalid stored calendar time` | the message does not match |
| S12 | `domain.py` | `valid_event_id` checks only the length | `test_a_calendar_write_that_breaks_a_rule_is_refused[upper-event]` | refused, `invalid event id` | accepted, and Google would refuse the id later |
| S13 | `schema.py` | drop `UNIQUE (task, kind)` from `calendar_queue` | `test_queueing_again_supersedes_the_row_and_keeps_its_id_event_and_first_queued_at` | one row, superseded, still `c1` | the upsert has no conflict target, so either the write raises or a second row appears |

S1 and S2 are the two halves of "superseded in place": the row must keep its identity and its age
while its content changes. S3 and S4 are the two edges of the claim, and both are easy to get
subtly wrong in SQL. S10 and S13 check that the invariant is enforced twice, in Python and in the
table, which is deliberate: the `CHECK` is what stops a later phase writing a half-shaped row.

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

## 5. Searches

Each must print nothing. They are the spec's "Searches" block, Q1 to Q9 in that order.

| # | What it proves | Command |
| --- | --- | --- |
| Q1 | every given marker is gone | `git grep --untracked -n -F 'xfail' -- tests` |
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

Not acceptable: an edited shipped migration, a new dependency, a new setting, a change to
`docket.core`, a `# pragma: no cover`, any part of the planner (a module, a `DesiredEvent`, a
`Done: ` prefix or a date worked out from an instant), or a calendar row that carries anything
about a task beyond its title and times.

## 7. Verdict

PASS requires: G1 to G12 as written, all thirteen spot checks biting, the probe at `FAILURES 0`,
all nine searches silent, and the diff confined to the Scope table. Record the passed count from G2
in the review's head, one row per requirement AC-1 to AC-9 with `file:line` evidence, and note for
the owner that the roadmap's 7a entry still says "specified" until this review passes.
