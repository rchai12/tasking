# Verifying Phase 7b: The calendar planner

Spec: `docs/phases/phase-07b-calendar-planner.md`. Read it first; this guide only says how to
check it. Phase 7b is the pure planner only: `docket.calendar_plan` says what events a task
should have and which operations close the gap against last-written values. **A change to
`docket.core`, a queued calendar write, or any HTTP is a finding, not a bonus.** Much of the
risk here is in what must not appear, so the searches matter as much as the gates.

N = 2409, the total of Phase 7a's review (`docs/reviews/phase-07a-calendar-queue.md:4`). Given
test count: **43 cases** from 20 functions, all in `tests/unit/test_calendar_plan.py`, all
behind strict `xfail` markers committed with the spec. The Start line is at least
`2409 passed, 43 xfailed`. The finished phase must reach at least **2452 passed** (2409 + 43)
with 0 xfailed.

## 1. Coder ran

From the `## Phase 7b:` entry in `docs/progress.md`, confirm: the Start line
(`2409 passed, 43 xfailed` or a later honest count that still shows 43 xfailed),
`scripts/check.py` ending `All checks passed.` with its counts, and the changed files. Two
tracked paths plus one new module is the whole phase. If the entry lists `src/docket/core.py`,
`src/docket/store.py`, `pyproject.toml` or anything under `docs/` other than
`docs/progress.md`, that is a finding before you run anything.

Stop with FAIL ("the coder did not run") if any of these is missing:

- `src/docket/calendar_plan.py`
- `grep -c "^## Phase 7b: " docs/progress.md` prints `1`

Stop with FAIL ("the coder stopped") if that entry's first `Follow-ups` line starts with
`Stopped:`, as "A stopped coder" in `docs/phase-conventions.md` says. With no entry,
`git status --short` tells "the coder did not run" (no Scope path changed) from "the coder
broke off without reporting" (Scope paths changed; name them under `For the architect`).

Stop with FAIL ("the baseline is not committed") if
`git ls-files --error-unmatch docs/phases/phase-07b-calendar-planner.md tests/unit/test_calendar_plan.py docs/verification/probe-07b.py`
fails: the diff gates can only be judged against a committed spec and given files. If the
coder's work is already committed, judge every `git diff HEAD` gate against the spec's commit
(`git log --diff-filter=A --format=%h -1 -- docs/phases/phase-07b-calendar-planner.md`).

## 2. Gates

Run each from the repository root. These are the spec's Acceptance rows in order, as G1 to
G13, with one gate of this guide's own inserted as G14.

| # | Command | Must show |
| --- | --- | --- |
| G1 | `.venv/bin/python -m pytest --no-cov -q` | at least `2452 passed`, 0 failed, 0 skipped, 0 xfailed: all 20 marked sites are gone |
| G2 | `.venv/bin/python scripts/check.py --first core` | last line `All checks passed.`; `tests (core): passed`; at least 2452 passed (N 2409 + 43 given cases), 0 failed, 0 skipped, 0 xfailed; no warnings summary; every line of the `Sections:` table shows 0 failed |
| G3 | `.venv/bin/python -m pytest tests/unit/test_calendar_plan.py --no-cov -q` | `43 passed` |
| G4 | `.venv/bin/python -m coverage report --show-missing` | `TOTAL` at `100%`, 0 missing and 0 partial branches, with `src/docket/calendar_plan.py` present and at 100% |
| G5 | `git diff HEAD --name-only -- src scripts tests` | exactly `scripts/critical_modules.txt` and `tests/unit/test_calendar_plan.py`. No `src/docket/core.py` |
| G6 | `git status --porcelain -- src scripts tests` | the same paths, plus exactly one untracked line, `?? src/docket/calendar_plan.py` |
| G7 | `git diff HEAD --numstat -- tests` | one row: `0` insertions and `20` deletions for `tests/unit/test_calendar_plan.py`. Read the diff: each deletion is an `@pytest.mark.xfail(...)` line. The `MARK` constant stays |
| G8 | `.venv/bin/python docs/verification/probe-07b.py` | every line ends in `ok`, last line `FAILURES 0` |
| G9 | `.venv/bin/python docs/verification/probe-07a.py` | two `ok` lines, last line `FAILURES 0` |
| G10 | `.venv/bin/python -m ruff format --check .` | nothing to reformat |
| G11 | `.venv/bin/python scripts/check_reports.py --phase 7b` | `Reports OK.` |
| G12 | `.venv/bin/python -m pip list \| wc -l` | the same number as before the phase: no dependency was added |
| G13 | `git diff HEAD --stat -- docs/verification/probe-07b.py docs/verification/probe-07a.py` | no output |
| G14 | `git diff HEAD -- src/docket/core.py src/docket/store.py src/docket/domain.py pyproject.toml` | no output |

G4 is the gate most likely to catch a refusal branch nobody reaches. G5, G6 and G14 protect
the trim: this phase does not queue and does not touch core. G9 keeps 7a's frozen probe green.

## 3. Spot checks

Apply each mutation to the finished code, run the deciding test, see the "Broken" value,
revert. Every one of these must fail; a surviving mutation is a defect in this guide, not in
the coder's work. Every deciding test lives in `tests/unit/test_calendar_plan.py`.

| # | Module | Change | Deciding test | Correct | Broken |
| --- | --- | --- | --- | --- | --- |
| S1 | `calendar_plan.py` | the all-day date is `deadline.at.date()` instead of the date in `deadline.zone` | `test_the_local_date_of_an_all_day_event_follows_the_deadlines_own_zone` | day `2026-11-20` for `2026-11-21 02:00Z` | day `2026-11-21` |
| S2 | `calendar_plan.py` | a done task keeps `task.title` with no `Done: ` prefix | `test_a_done_task_keeps_its_events_with_done_in_front_of_the_title` | title `Done: Synthetic calendar task` | title `Synthetic calendar task` |
| S3 | `calendar_plan.py` | a timed deadline lasts 60 minutes | `test_a_deadline_with_a_time_is_a_thirty_minute_timed_event` | end `2026-11-20 22:30Z` | end `2026-11-20 23:00Z` |
| S4 | `calendar_plan.py` | a matching link still yields a `patch` | `test_nothing_is_planned_when_the_link_already_matches[deadline]` | `()` | one `patch` |
| S5 | `calendar_plan.py` | the work event is planned before the deadline event | `test_a_task_with_both_wants_the_deadline_event_first` | deadline then work | work then deadline |
| S6 | `calendar_plan.py` | `DesiredEvent` skips its shape check | `test_an_event_is_either_all_day_or_timed_and_never_empty[neither]` | `CalendarPlanError`, `invalid calendar event` | the event is constructed |
| S7 | `calendar_plan.py` | `cancelled` is treated like `done` | `test_a_cancelled_task_wants_no_event_at_all` | `()` | two events, titles prefixed |
| S8 | `calendar_plan.py` | a delete carries the last desired event | `test_a_link_with_no_event_is_a_delete_and_carries_no_event` | `event` is `None` | `event` is a `DesiredEvent` |
| S9 | `calendar_plan.py` | `in_progress` is treated like `cancelled` | `test_a_task_with_both_wants_the_deadline_event_first` | two events, verbatim titles | `()` |
| S10 | `calendar_plan.py` | comparison uses only the title | `test_a_link_that_differs_in_any_field_is_a_patch[zone]` | one `patch` | `()` |
| S11 | `calendar_plan.py` | `plan_events` reads `clock.now()` | `test_planning_reads_no_clock_no_ids_and_no_store` | two equal plans, no reads | `UnexpectedRead` |
| S12 | `calendar_plan.py` | an unknown kind is accepted | `test_an_event_of_an_unknown_kind_is_refused` | `invalid calendar kind` | the event is constructed |
| S13 | `calendar_plan.py` | a backwards span is accepted | `test_an_event_is_either_all_day_or_timed_and_never_empty[backwards]` | `invalid calendar event` | the event is constructed |
| S14 | `calendar_plan.py` | a non-UTC aware instant is accepted | `test_an_event_is_either_all_day_or_timed_and_never_empty[offset]` | `invalid calendar event` | the event is constructed |
| S15 | `calendar_plan.py` | every event's zone is hardcoded to `America/New_York` | `test_each_event_keeps_the_zone_it_was_given[deadline]` | zone `America/Chicago` | zone `America/New_York` |
| S16 | `calendar_plan.py` | the work event copies `deadline.zone` | `test_each_event_keeps_the_zone_it_was_given[work]` | work zone `America/Chicago` | work zone `America/New_York` |
| S17 | `calendar_plan.py` | a start-only difference is ignored | `test_a_timed_link_that_differs_in_start_or_end_is_a_patch[start]` | one `patch` | `()` |
| S18 | `calendar_plan.py` | the first of two links of one kind is compared | `test_when_two_links_share_a_kind_the_last_one_is_compared[last-matches]` | `()` | one `patch` |
| S19 | `calendar_plan.py` | the all-day date uses hardcoded `America/New_York` instead of `deadline.zone` | `test_each_event_keeps_the_zone_it_was_given[chicago-date]` | day `2026-11-20` | day `2026-11-21` |
| S20 | `calendar_plan.py` | a UTC start with a non-UTC end is accepted | `test_an_event_is_either_all_day_or_timed_and_never_empty[end-offset]` | `invalid calendar event` | the event is constructed |
| S21 | `calendar_plan.py` | a timed deadline's zone is hardcoded to `America/New_York` | `test_each_event_keeps_the_zone_it_was_given[chicago-timed]` | zone `America/Chicago` | zone `America/New_York` |
| S22 | `calendar_plan.py` | a matching work link still yields a `patch` | `test_nothing_is_planned_when_the_link_already_matches[work]` | `()` | one `patch` |
| S23 | `calendar_plan.py` | a differing work link is ignored | `test_a_work_link_that_differs_is_a_patch[title]` | one `patch` | `()` |
| S24 | `calendar_plan.py` | a UTC start with a naive end is accepted | `test_an_event_is_either_all_day_or_timed_and_never_empty[end-naive]` | `invalid calendar event` | the event is constructed |
| S25 | `calendar_plan.py` | a matching timed deadline link still yields a `patch` | `test_nothing_is_planned_when_the_link_already_matches[timed]` | `()` | one `patch` |
| S26 | `calendar_plan.py` | a leftover work link on an open task is ignored | `test_a_link_with_no_event_is_a_delete_and_carries_no_event` | deadline `insert` and work `delete` | deadline `insert` only |
| S27 | `calendar_plan.py` | a non-UTC start with a UTC end is accepted | `test_an_event_is_either_all_day_or_timed_and_never_empty[start-offset]` | `invalid calendar event` | the event is constructed |
| S28 | `calendar_plan.py` | a missing start is accepted | `test_an_event_is_either_all_day_or_timed_and_never_empty[no-start]` | `invalid calendar event` | the event is constructed |
| S29 | `calendar_plan.py` | a done task's operations keep the unprefixed title | `test_a_done_task_keeps_its_events_with_done_in_front_of_the_title` | one `patch`, title `Done: Synthetic calendar task` | `()` |

S1 is the zone rule, including the carried late instant. S2 and S7 are the two ended states:
done keeps events, cancelled drops them. S9 keeps `in_progress` on the open path. S4, S10,
S22, S23 and S25 are comparison by value for each kind. S13, S14, S20, S24, S27 and S28 pin
the span and UTC rules. S15, S16 and S21 pin each event's own zone. S18 pins last-link-wins.
S19 pins that the all-day date follows `deadline.zone`, not a hardcoded zone. S26 pins that a
delete is a link with no desired event, including when the task is still open. S29 pins that
done operations use the prefixed title.

## 4. Probe

`.venv/bin/python docs/verification/probe-07b.py`, run from the repository root, must print
three `ok` lines and end with `FAILURES 0`. `--oracle-only` must print the oracle line and
`FAILURES 0` even before the planner exists.

The probe is a given file: do not edit it. A stop at the probe's own `assert` lines, before
its self-check prints `ok`, is the probe's fault: report it under "For the architect", not as
a finding. It touches no network, Keychain or real data folder.

The oracle checks the worked instants with `zoneinfo` and `timedelta` alone, including the
instant that is still the 20th in `America/Chicago` and already the 21st in `America/New_York`.
The two planner checks then ask the module for the same dates, the done title, a cancelled
task, `in_progress`, a Chicago all-day date, a Chicago timed deadline zone, the four
operation kinds, a matching work link and a differing work link. On today's code those two
checks print `FAIL` because `docket.calendar_plan` is missing.
`docs/verification/probe-07a.py` stays frozen and must still print `FAILURES 0`.

## 5. Searches

Each must print nothing. They are the spec's "Searches" block, Q1 to Q12 in that order.

| # | What it proves | Command |
| --- | --- | --- |
| Q1 | every given marker is gone | `git grep --untracked -n -F 'xfail' -- tests` |
| Q2 | no outbound HTTP arrived before sign-in | `git grep --untracked -n -E 'httpx\|requests\|urllib\|http\.client' -- src` |
| Q3 | nothing but the planner module names the planner | `git grep --untracked -n -E 'calendar_plan\|plan_events\|plan_operations' -- src ':!src/docket/calendar_plan.py'` |
| Q4 | this phase queues nothing | `git grep --untracked -n -E 'queue_calendar_write\|calendar_queue\|calendar_links' -- src/docket/core.py src/docket/calendar_plan.py` |
| Q5 | the planner names no vendor and no secret | `git grep --untracked -n -i -E 'google\|oauth\|token' -- src/docket/calendar_plan.py` |
| Q6 | the planner reads no clock, id, settings, store or core | `git grep --untracked -n -E 'clock\.now\|ids\.new_id\|get_settings\|from docket\.(store\|core\|clock\|ids\|config)' -- src/docket/calendar_plan.py` |
| Q7 | the phase adds no setting | `git grep --untracked -n -F 'DOCKET_' -- src/docket/calendar_plan.py` |
| Q8 | no coverage was waived | `git grep --untracked -n -F 'pragma: no cover' -- src` |
| Q9 | no chat-service text | `git grep --untracked -n -E 'Discord\|discord' -- src` |
| Q10 | no retired client | `git grep --untracked -n -i conductor -- src` |
| Q11 | time is read only in clock.py, through the module | `git grep --untracked -n -E 'datetime\.now\|datetime\.utcnow\|date\.today\|time\.time\(\|from docket\.(clock\|ids) import' -- src ':!src/docket/clock.py'` |
| Q12 | no model client | `git grep --untracked -n -E 'ollama\|anthropic\|openai\|langchain' -- src` |

(In the table, `\|` is a `|` in the command.)

Q3 is the trim's gate in search form: 7c is the first caller. Q6 allows ZoneInfo and
astimezone, which the all-day date needs. None of these forbids the word calendar.

## 6. Reasonable variations

Accept these.

- Private helpers inside `calendar_plan.py`, and whether comparison builds a dict of links by
  kind or scans the sequence.
- Whether `plan_operations` calls `plan_events` or rebuilds the same events.
- Mapping a missing link with `next(..., None)` or with a dict lookup.
- A docstring on the new module and on each new function, in the house style.
- `Linked` satisfied by a frozen test fake whose fields are `kind`, `title`, `zone`, `day`,
  `start` and `end`.

Not acceptable: a change to `docket.core`, a queued write, a new dependency, a new setting, a
`# pragma: no cover`, an all-day date taken from UTC, a done task that loses its events, a
matching link that still patches, or a calendar value beyond title and times.

## 7. Verdict

PASS requires: G1 to G14 as written, all twenty-nine spot checks biting, the probe at `FAILURES 0`,
all twelve searches silent, and the diff confined to the Scope table. Record the passed count
from G2 in the review's head, one row per requirement AC-1 to AC-7 with `file:line` evidence,
and note for the owner that the roadmap's 7b entry still says "specified" until this review
passes.
