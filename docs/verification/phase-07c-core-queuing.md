# Verifying Phase 7c: Core queuing

Spec: `docs/phases/phase-07c-core-queuing.md`. Read it first; this guide only says how to
check it. Phase 7c makes `docket.core` queue calendar operations in the same transaction as
every approved change, and still sends nothing. **Any HTTP, any claim or settle from core,
or a drain thread is a finding, not a bonus.** Much of the risk here is in what must not
appear, so the searches matter as much as the gates.

N = 2452, the total of Phase 7b's review (`docs/reviews/phase-07b-calendar-planner.md:4`). Given
test count: **33 cases** from 30 functions, in `tests/unit/test_event_ids.py` (1) and
`tests/integration/test_calendar_core.py` (32), all behind strict `xfail` markers committed
with the spec. The Start line is at least `2452 passed, 33 xfailed`. The finished phase must
reach at least **2485 passed** (2452 + 33) with 0 xfailed.

## 1. Coder ran

From the `## Phase 7c:` entry in `docs/progress.md`, confirm: the Start line
(`2452 passed, 33 xfailed` or a later honest count that still shows 33 xfailed),
`scripts/check.py` ending `All checks passed.` with its counts, and the changed files. If
the entry lists `src/docket/store.py`, `src/docket/calendar_plan.py`, `pyproject.toml`,
`AGENTS.md`, `docs/architecture.md`, `docs/decisions.md` or `docs/roadmap.md`, that is a
finding before you run anything.

Stop with FAIL ("the coder did not run") if any of these is missing:

- `ids.new_event_id` in `src/docket/ids.py`
- a calendar queue write from `src/docket/core.py`
- `grep -c "^## Phase 7c: " docs/progress.md` prints `1`

Stop with FAIL ("the coder stopped") if that entry's first `Follow-ups` line starts with
`Stopped:`, as "A stopped coder" in `docs/phase-conventions.md` says. With no entry,
`git status --short` tells "the coder did not run" (no Scope path changed) from "the coder
broke off without reporting" (Scope paths changed; name them under `For the architect`).

Stop with FAIL ("the baseline is not committed") if
`git ls-files --error-unmatch docs/phases/phase-07c-core-queuing.md tests/unit/test_event_ids.py tests/integration/test_calendar_core.py docs/verification/probe-07c.py`
fails: the diff gates can only be judged against a committed spec and given files. If the
coder's work is already committed, judge every `git diff HEAD` gate against the spec's commit
(`git log --diff-filter=A --format=%h -1 -- docs/phases/phase-07c-core-queuing.md`).

## 2. Gates

Run each from the repository root. These are the spec's Acceptance rows in order, as G1 to
G15, with one gate of this guide's own inserted as G16.

| # | Command | Must show |
| --- | --- | --- |
| G1 | `.venv/bin/python -m pytest --no-cov -q` | at least `2485 passed`, 0 failed, 0 skipped, 0 xfailed: all 30 marked sites are gone |
| G2 | `.venv/bin/python scripts/check.py --first core` | last line `All checks passed.`; `tests (core): passed`; at least 2485 passed (N 2452 + 33 given cases), 0 failed, 0 skipped, 0 xfailed; no warnings summary; every line of the `Sections:` table shows 0 failed |
| G3 | `.venv/bin/python -m pytest tests/unit/test_event_ids.py tests/integration/test_calendar_core.py --no-cov -q` | `33 passed` |
| G4 | `.venv/bin/python -m coverage report --show-missing` | `TOTAL` at `100%`, 0 missing and 0 partial branches, with `src/docket/core.py` present and at 100% |
| G5 | `git diff HEAD --name-only -- src scripts tests` | exactly `src/docket/core.py`, `src/docket/ids.py`, `tests/unit/test_event_ids.py` and `tests/integration/test_calendar_core.py`. No `src/docket/store.py` |
| G6 | `git status --porcelain -- src scripts tests` | the same paths |
| G7 | `git diff HEAD --numstat -- tests` | two rows: `0` insertions and `1` deletion for `tests/unit/test_event_ids.py`, and `0` insertions and `29` deletions for `tests/integration/test_calendar_core.py`. Read the diff: each deletion is an `@pytest.mark.xfail(...)` line. The `MARK` constant stays |
| G8 | `.venv/bin/python docs/verification/probe-07c.py` | every line ends in `ok`, last line `FAILURES 0` |
| G9 | `.venv/bin/python docs/verification/probe-07b.py` | every line ends in `ok`, last line `FAILURES 0` |
| G10 | `.venv/bin/python docs/verification/probe-07a.py` | two `ok` lines, last line `FAILURES 0` |
| G11 | `.venv/bin/python -m ruff format --check .` | nothing to reformat |
| G12 | `.venv/bin/python scripts/check_reports.py --phase 7c` | `Reports OK.` |
| G13 | `.venv/bin/python -m pip list \| wc -l` | the same number as before the phase: no dependency was added |
| G14 | `git diff HEAD --stat -- docs/verification/probe-07c.py docs/verification/probe-07b.py docs/verification/probe-07a.py` | no output |
| G15 | `git diff HEAD -- src/docket/store.py src/docket/calendar_plan.py src/docket/domain.py src/docket/schema.py pyproject.toml AGENTS.md docs/architecture.md docs/decisions.md` | no output |
| G16 | `git diff HEAD -- AGENTS.md docs/architecture.md docs/decisions.md` | no output: those replacements wait for a later docs agent |

G4 is the gate most likely to catch a branch nobody reaches. G5, G6 and G15 protect the
trim: this phase queues and does not drain. G9 and G10 keep the frozen probes green.
G16 keeps the coder out of the three docs files.

## 3. Spot checks

Apply each mutation to the finished code, run the deciding test, see the "Broken" value,
revert. Every one of these must fail; a surviving mutation is a defect in this guide, not in
the coder's work. Deciding tests live in the two given files.

| # | Module | Change | Deciding test | Correct | Broken |
| --- | --- | --- | --- | --- | --- |
| S1 | `ids.py` | `new_event_id` returns `new_id()` after `new_id` is stubbed to `ffff` | `test_new_event_id_is_valid_and_independent_of_new_id` | a 32-character hex id | `ffff` |
| S2 | `core.py` | create queues nothing | `test_creating_a_task_with_a_date_only_deadline_queues_an_all_day_insert` | one all-day insert | `[]` |
| S3 | `core.py` | a timed deadline is queued as all-day | `test_creating_a_task_with_a_timed_deadline_queues_a_thirty_minute_insert` | start `2026-11-20 19:00Z` | `day` set, times `None` |
| S4 | `core.py` | the work event is queued before the deadline event | `test_creating_a_task_with_both_queues_deadline_then_work` | deadline then work | work then deadline |
| S5 | `core.py` | a title edit after settle queues nothing | `test_a_title_edit_after_settle_queues_a_patch` | one `patch` | `[]` |
| S6 | `core.py` | done after settle keeps the unprefixed title | `test_done_after_settle_queues_a_patch_with_done_in_front` | title `Done: Synthetic calendar task` | title `Synthetic calendar task` |
| S7 | `core.py` | cancel after settle queues a patch instead of a delete | `test_cancel_after_settle_queues_a_delete` | action `delete` | action `patch` |
| S8 | `core.py` | an unsent insert becomes a patch when the deadline changes | `test_an_unsent_insert_stays_an_insert_when_the_deadline_changes` | action `insert` | action `patch` |
| S9 | `core.py` | cancel before send leaves the insert waiting | `test_cancelling_before_send_queues_a_delete_with_the_same_event_id` | action `delete` | action `insert` |
| S10 | `core.py` | done before send patches instead of keeping the insert | `test_done_before_send_keeps_the_insert_and_prefixes_the_title` | action `insert`, title prefixed | action `patch` |
| S11 | `core.py` | an edit back to the link drops the waiting row | `test_an_edit_back_to_the_link_replaces_the_waiting_patch` | one patch, title `Synthetic calendar task` | `[]` |
| S12 | `core.py` | an older task's title edit queues nothing | `test_editing_an_older_task_queues_its_events` | one insert | `[]` |
| S13 | `core.py` | done of an older task queues an insert | `test_start_done_and_cancel_of_an_older_task_queue_nothing[done]` | `[]` after done | one insert after done |
| S14 | `core.py` | reopen of an older done task queues nothing | `test_reopening_an_older_done_task_queues_its_events` | one insert | `[]` |
| S15 | `core.py` | snooze queues a write | `test_snooze_and_an_email_link_queue_nothing[snooze]` | the same waiting rows | an extra row or a changed row |
| S16 | `core.py` | a failed queue keeps the task | `test_a_failed_queue_rolls_the_task_change_back` | `store.tasks() == []` | task `t1` stored |
| S17 | `core.py` | create reads the clock a second time for the queue | `test_queuing_adds_no_audit_row` | one audit row, one queue row | `StopIteration` |
| S18 | `core.py` | the all-day date is the UTC date | `test_the_all_day_date_follows_the_deadlines_zone_across_dst` | day `2026-03-07` | day `2026-03-08` |
| S19 | `core.py` | clearing a deadline after settle queues nothing | `test_clearing_a_deadline_after_settle_queues_a_delete` | one delete | `[]` |
| S20 | `core.py` | a keyed create queues nothing | `test_keyed_create_and_edit_queue_the_same_way` | one insert | `[]` |
| S21 | `core.py` | start of a queued task queues another insert | `test_start_of_a_queued_task_queues_nothing_more` | the same waiting rows | a second write or a changed action |
| S22 | `core.py` | create with neither a deadline nor a work time still queues | `test_creating_a_task_with_neither_queues_nothing` | `[]` before the later deadline edit | one row before that edit |
| S23 | `core.py` | a work-only create queues a deadline row | `test_creating_a_task_with_a_work_time_queues_a_timed_work_insert` | kind `work` | kind `deadline` |
| S24 | `core.py` | a deadline change after settle keeps the old day | `test_a_deadline_change_after_settle_queues_a_patch` | timed patch | all-day patch |
| S25 | `core.py` | a work-time change after settle queues nothing | `test_a_work_time_change_after_settle_queues_a_patch` | one work patch | `[]` |
| S26 | `core.py` | reopen after a settled cancel reuses the deleted event id without drawing a new one when no row remains | `test_reopen_after_a_settled_cancel_queues_an_insert` | insert with the second stubbed id | insert with the first id, or `[]` |
| S27 | `core.py` | a repeat title edit queues another patch | `test_a_repeat_change_queues_nothing_more` | the same waiting rows | a changed `next_try_at` or a second row |
| S28 | `core.py` | queuing writes a second audit row | `test_queuing_adds_no_audit_row` | one audit row | two audit rows |
| S29 | `core.py` | an in-progress title edit queues nothing | `test_in_progress_keeps_the_same_events_as_open` | one patch | `[]` |
| S30 | `ids.py` | `new_event_id` returns uppercase hex | `test_new_event_id_is_valid_and_independent_of_new_id` | lowercase | uppercase, `valid_event_id` false |
| S31 | `core.py` | keyed done after settle queues nothing | `test_keyed_done_after_settle_queues_a_patch` | one patch, title `Done: Synthetic calendar task` | `[]` |
| S32 | `core.py` | reopen while a delete is still waiting draws a fresh event id | `test_reopen_while_a_delete_is_still_waiting_keeps_the_event_id` | insert with the original event id | insert with a second id, or `[]` |
| S33 | `core.py` | reopen of a done task that has a link queues nothing | `test_done_after_settle_queues_a_patch_with_done_in_front` | after the reopen, one patch, title `Synthetic calendar task` | `[]` |
| S34 | `core.py` | a deadline change that differs only in zone is treated as no difference | `test_a_deadline_change_after_settle_queues_a_patch` | after the second edit, one patch, zone `America/Chicago` | `[]` |
| S35 | `core.py` | a work-time change that differs only in zone is treated as no difference | `test_a_work_time_change_after_settle_queues_a_patch` | after the second edit, one patch, zone `America/Chicago` | `[]` |
| S36 | `core.py` | reopen while the delete of a linked event waits queues an insert | `test_cancel_after_settle_queues_a_delete` | after the reopen, action `patch` | action `insert` |

S1 and S30 pin the separate id source. S2 to S4 and S22 to S23 are create. S5 to S7 and
S24 to S25 are edits and ended states after settle. S8 to S11 are pending-row rules.
S12 to S14 are the older-task rule. S15 is snooze. S16 is rollback. S17 is the single
clock read. S18 is the zone rule across the spring change. S26 is a fresh id after the
link is gone. S31 pins the keyed state path. S32 pins reopen while a delete is still
waiting and nothing was ever sent. S33 and S36 pin reopen of an event the calendar already
has: after a settled done, and while its delete still waits. S34 and S35 pin the zone as a
compared value. S33 to S36 are decided by the last assertion of their tests, so the earlier
assertions must still pass under the mutation.

## 4. Probe

`.venv/bin/python docs/verification/probe-07c.py`, run from the repository root, must print
five `ok` lines and end with `FAILURES 0`. `--oracle-only` must print the oracle line and
`FAILURES 0` even before core queues.

The probe is a given file: do not edit it. A stop at the probe's own `assert` lines, before
its self-check prints `ok`, is the probe's fault: report it under "For the architect", not as
a finding. It touches no network, Keychain or real data folder.

The oracle checks the worked instants with `zoneinfo` and `timedelta` alone. The four core
checks then ask `new_event_id` for a valid id, create an all-day insert and reopen the
store, cancel before send, and plant an older task that done leaves alone and a title edit
inserts. On today's code those four checks print `FAIL` because `new_event_id` is missing
and create queues nothing.
`docs/verification/probe-07a.py` and `docs/verification/probe-07b.py` stay frozen and must
still print `FAILURES 0`.

## 5. Searches

Each must print nothing. They are the spec's "Searches" block, Q1 to Q12 in that order.

| # | What it proves | Command |
| --- | --- | --- |
| Q1 | every given marker is gone | `git grep --untracked -n -F 'xfail' -- tests` |
| Q2 | no outbound HTTP arrived before sign-in | `git grep --untracked -n -E 'httpx\|requests\|urllib\|http\.client' -- src` |
| Q3 | the thin layers do not queue | `git grep --untracked -n -E 'queue_calendar_write\|plan_events\|plan_operations\|new_event_id' -- src/docket/cli.py src/docket/writes.py src/docket/intake.py src/docket/mcp_server src/docket/web.py` |
| Q4 | core does not drain | `git grep --untracked -n -E 'claim_calendar_writes\|fail_calendar_write\|settle_calendar_write' -- src/docket/core.py` |
| Q5 | core and ids name no vendor and no secret | `git grep --untracked -n -i -E 'google\|oauth\|token' -- src/docket/core.py src/docket/ids.py` |
| Q6 | core does not mint event ids with new_id | `git grep --untracked -n -F 'ids.new_id' -- src/docket/core.py` |
| Q7 | the phase adds no setting | `git grep --untracked -n -F 'DOCKET_' -- src/docket/core.py src/docket/ids.py` |
| Q8 | no coverage was waived | `git grep --untracked -n -F 'pragma: no cover' -- src` |
| Q9 | no chat-service text | `git grep --untracked -n -E 'Discord\|discord' -- src` |
| Q10 | no retired client | `git grep --untracked -n -i conductor -- src` |
| Q11 | time is read only in clock.py, through the module | `git grep --untracked -n -E 'datetime\.now\|datetime\.utcnow\|date\.today\|time\.time\(\|from docket\.(clock\|ids) import' -- src ':!src/docket/clock.py'` |
| Q12 | no model client | `git grep --untracked -n -E 'ollama\|anthropic\|openai\|langchain' -- src` |

(In the table, `\|` is a `|` in the command.)

Q3 is the layering gate: CLI, writes, intake, MCP and the web routes stay thin. Q4 keeps
7c from draining. Q6 allows `ids.new_event_id`. None of these forbids the word calendar.
The design-doc replacements in the spec's Docs section wait for a later docs agent, so this
guide does not search those files.

## 6. Reasonable variations

Accept these.

- Private helpers inside `core.py`, and whether comparison builds a dict of pending rows
  by kind or scans the lists.
- Whether core calls `plan_operations` on adapted pending values or decides insert, patch
  and delete itself from `plan_events`, as long as the given rows match.
- A private frozen adapter whose fields are `kind`, `title`, `zone`, `day`, `start` and
  `end`.
- A docstring on `new_event_id` and on each new helper, in the house style.
- Queueing after the audit and reminder writes, or before them, inside the same
  transaction.

Not acceptable: HTTP, a drain, a settle from core, a new dependency, a new setting, a
`# pragma: no cover`, an event id drawn from `new_id`, an extra clock read, a patch of a
kind that has no link, an older task's done that inserts, a failed queue that keeps the
task, a calendar value beyond title and times, or an edit of `AGENTS.md`,
`docs/architecture.md` or `docs/decisions.md`.

## 7. Verdict

PASS requires: G1 to G16 as written, all thirty-six spot checks biting, the probe at
`FAILURES 0`, all twelve searches silent, and the diff confined to the Scope table. Record
the passed count from G2 in the review's head, one row per requirement AC-1 to AC-8 with
`file:line` evidence, and note for the owner that the roadmap's 7c entry still says
"specified" until this review passes, and that the Docs replacements in the spec still wait
for a later docs agent.
