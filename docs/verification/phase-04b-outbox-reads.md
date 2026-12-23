# Verification guide: Phase 4b (the queue-only loop and the outbox read tools)

Spec: `docs/phases/phase-04b-outbox-reads.md`. Follow `docs/phase-conventions.md` ("For the verifier"). Never connect to Google, Microsoft Graph, Discord, Hermes, the email service or Conductor, never read the Keychain, and never open the real data folder. Nothing here starts a real Hermes: the probe and the given tests are both ends of the conversation.

## 1. Coder ran

Stop with FAIL ("the coder did not run") if any of these is missing:

- `grep -c "^## Phase 4b: " docs/progress.md` prints `1`

Stop with FAIL ("the coder stopped") if that entry's first `Follow-ups` line starts with `Stopped:`, as "A stopped coder" in `docs/phase-conventions.md` says. With no entry, `git status --short` tells "the coder did not run" (no Scope path changed) from "the coder broke off without reporting" (Scope paths changed; name them under `For the architect`).

Stop with FAIL ("the baseline is not committed") if `git ls-files --error-unmatch docs/phases/phase-04b-outbox-reads.md tests/integration/test_queued_sends_list.py tests/integration/test_queue_only_loop.py tests/integration/test_reads_outbox.py tests/integration/test_mcp_outbox.py docs/verification/probe-04b.py` fails: the diff gates can only be judged against a committed spec and given files. If the coder's work is already committed (a commit after the spec's, and a clean tree), judge every `git diff HEAD` gate against the spec's commit instead (`git log --diff-filter=A --format=%h -1 -- docs/phases/phase-04b-outbox-reads.md`), and the `git status --short` gate with `git diff <that commit> --name-status`.

## 2. Gates

Run each from the repository root, in this order: `.venv/bin/python scripts/accept.py --phase 4b --guide` runs them and the searches, one line each. Given test count: 33 (32 behind markers plus the unmarked ordering test the spec's Corrections item 6 adds). The spec's Start count was derived by arithmetic from N = 2229, not by running pytest: in G1 and G2 judge the **sum**, and treat a different split with the right sum as a note, not a finding. The spec's Corrections section records the three defects a first verification run found in the given files (two strict XPASSes and one formatting fault) and the counts below are the corrected ones. Corrections item 6 then added one unmarked test after the phase first passed, because spot check S10's mutation did not fail the given test it named; G2, G3, G10 and S10 below are the counts and the row that moved with it.

| # | Command | Must show |
|---|---|---|
| G1 | `.venv/bin/python -m pytest --no-cov -q --ignore=tests/integration/test_queued_sends_list.py --ignore=tests/integration/test_queue_only_loop.py --ignore=tests/integration/test_reads_outbox.py --ignore=tests/integration/test_mcp_outbox.py` | at least 2229 passed, 0 failed, 0 xfailed (the 57 markers are gone, so the 29 re-pinned tests pass again; a `*_more.py` file adds to the count) |
| G2 | `.venv/bin/python scripts/check.py --first core` | last line `All checks passed.`; summary lists `tests (core): passed`; at least 2262 passed, 0 failed, 0 skipped, 0 xfailed; no warnings summary; every line of the `Sections:` table shows 0 failed |
| G3 | `.venv/bin/python -m pytest tests/integration/test_queued_sends_list.py tests/integration/test_queue_only_loop.py tests/integration/test_reads_outbox.py tests/integration/test_mcp_outbox.py --no-cov -q` | `33 passed` |
| G4 | `.venv/bin/python -m coverage report --include=src/docket/reminders.py,src/docket/service.py,src/docket/store.py,src/docket/_store_posts.py,src/docket/_store_digests.py,src/docket/reads.py,src/docket/mcp_server/server.py,src/docket/views.py --fail-under=100`, right after `check.py` | exit 0, `TOTAL` at `100%` |
| G5 | `.venv/bin/python docs/verification/probe-04b.py` | every line ends in `ok`; last line `FAILURES 0` |
| G6 | `grep -c "^## Phase 4b: " docs/progress.md` | `1` |
| G7 | `.venv/bin/python scripts/check_reports.py --phase 4b` | `Reports OK.` |
| G8 | `.venv/bin/python -m pip list --format=freeze \| wc -l` | the same count as before this phase (`52` when Phase 5g measured it); a higher count means a package was added, which is a finding |
| G9 | `git diff HEAD --stat -- docs/verification/probe-04b.py docs/verification/probe-04a.py docs/verification/probe-05g.py tests/fakes.py tests/support.py tests/conftest.py tests/sections.toml tests/mcp_cases.py tests/notifier_cases.py tests/integration/test_queued_sends.py docs/reviews AGENTS.md pyproject.toml scripts/check.py scripts/critical_modules.txt src/docket/cli.py src/docket/mcp_http.py src/docket/problems.py src/docket/domain.py src/docket/schema.py src/docket/config.py src/docket/launchd.py src/docket/web.py src/docket/core.py` | no output |
| G9b | `git diff HEAD --numstat -- src/docket/notifier.py` | `2	2`: requirement 13's two docstring lines and nothing else. Read the diff: a changed line of code there is a finding, and so is a docstring that still names Discord |
| G10 | `git diff HEAD --numstat -- tests/integration/test_queued_sends_list.py tests/integration/test_queue_only_loop.py tests/integration/test_reads_outbox.py tests/integration/test_mcp_outbox.py` | `0	6`, `0	10`, `17	8`, `0	8` for those files, in that order. The 17 added lines in `test_reads_outbox.py` are the architect's ordering test (Corrections item 6); read that diff, and treat any other added line there as a finding |
| G11 | `git diff HEAD --numstat -- tests/integration/test_service.py tests/integration/test_service_prune.py tests/integration/test_service_mcp.py tests/integration/test_loop_status.py tests/integration/test_mcp_http.py tests/integration/test_mcp_edits.py tests/e2e/test_cli_run.py tests/e2e/test_cli_run_mcp.py tests/e2e/test_cli_status.py tests/e2e/test_cli_status_problems.py` | `0	1`, `0	2`, `0	3`, `0	5`, `0	2`, `0	1`, `0	1`, `0	3`, `0	1`, `0	6` for those files, in that order (the five in `test_loop_status.py` are `marks=` lines inside `pytest.param`) |
| G12 | `git status --short` | only the Scope paths |

(In G8, `\|` is a `|` in the command.)

## 3. Spot checks

For a module under `src/`, write the change as an exact old and new text in the module the coder wrote and run `.venv/bin/python scripts/spot_check.py <module> --old '<old>' --new '<new>' --test '<deciding test>' --row S<n>`; it restores the module and prints one line. For any other file:
1. Copy the module outside the repository.
2. Make the change described in the module the coder wrote.
3. Run the deciding test with `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m pytest '<test>' --no-cov -q --tb=line`, and confirm it fails with the "Broken" value; rerun with `-vv` only when it doesn't.
4. Restore the module from your copy, delete `src/docket/__pycache__`, and confirm `git diff` is as before.

A different failure from the "Broken" column is a note, not a finding; a pass is a finding.

| # | Module | Change | Deciding test | Correct | Broken |
|---|---|---|---|---|---|
| S1 | `reminders.py`, `_send_due` | claim the posts even with no notifier (drop the `notifier is None` guard around `claim_posts`) | `tests/integration/test_queue_only_loop.py::test_a_pass_with_no_notifier_queues_one_post_and_claims_nothing` | `[("k1", None, None)]` | the claim instant instead of `None`, for example `assert [('k1', datetime(...), None)] == [('k1', None, None)]` |
| S2 | `reminders.py`, `_send_due` | count every claimable post rather than the posts queued this pass | `tests/integration/test_queue_only_loop.py::test_a_second_pass_with_no_notifier_queues_nothing_more` | `(1, 0)` | `assert (1, 1) == (1, 0)` |
| S3 | `reminders.py`, `send_digest` | return `True` whenever a digest exists, not only when this pass queued it | `tests/integration/test_queue_only_loop.py::test_the_digest_is_queued_once_a_day` | `(True, False)` | `assert (True, True) == (True, False)` |
| S4 | `reminders.py`, `send_digest` | skip the emptiness check when there is no notifier (return `False` without `mark_digest_sent`) | `tests/integration/test_queue_only_loop.py::test_an_emptied_digest_is_marked_sent_without_a_notifier` | `(None, NOW)` | `assert (None, None) == (None, datetime(2026, 11, 20, 16, tzinfo=UTC))` |
| S5 | `service.py`, serving | say `NO_NOTIFIER_LINE` and start no thread when the notifier is `None`, as before this phase | `tests/integration/test_service.py::test_without_a_notifier_the_loop_queues_beside_the_api` | `[(8767, True)]` and a recorded pass | the test fails in `first_pass`: `AssertionError: the loop recorded no pass within 10 seconds` |
| S6 | `service.py`, `NO_NOTIFIER_LINE` | put the old Discord text back | `tests/e2e/test_cli_run.py::test_run_says_where_and_that_reminders_are_queued` | the three lines ending `Reminders are queued for Hermes to claim.` | `assert [...'Reminders are not sent until Discord is connected.'] == [...'Reminders are queued for Hermes to claim.']` |
| S7 | `_store_posts.py`, `select_queued` | drop the `EXISTS` clause, so a post with only voided reminders is listed | `tests/integration/test_queued_sends_list.py::test_a_post_whose_reminders_are_all_voided_is_not_listed` | `[]` | `assert [Post(...)] == []` |
| S8 | `mcp_server/server.py`, `SendResult` | add `key: str` to the model and fill it from the send | `tests/integration/test_mcp_outbox.py::test_list_sends_never_carries_a_retry_key` | the answer holds no field whose name contains `key` | `assert ['key'] == []`; if the coder also kept `reads.QueuedSend` keyless, the model cannot be filled and the row fails on the build instead, which is also a fail |
| S9 | `reads.py`, `queued_sends` | keep every task of a digest, open or not | `tests/integration/test_reads_outbox.py::test_a_digest_leaves_out_a_task_that_ended` | one line, heading `... 1 task.` | `assert ['t1', 't2'] == ['t1']` |
| S10 | `reads.py`, `queued_sends` | sort by `(number, kind_rank, queued_at)` instead of `(queued_at, kind_rank, number)` | `tests/integration/test_reads_outbox.py::test_sends_sort_by_time_then_kind_then_number` | `[("post", "p2"), ("digest", "d1"), ("digest", "d2"), ("post", "p1")]` | first element `('digest', 'd1', ...)`, the whole list `[d1, p1, d2, p2]`. Do **not** use `test_sends_come_back_oldest_first` here: its post and digest are both row number 1, so this mutation passes it (Corrections item 6) |
| S11 | `reads.py`, `status_record` | read `clock.now()` twice (once for the queue, once for the problems) | `tests/integration/test_mcp_outbox.py::test_the_two_tools_read_the_clock_once` | `1` | `assert 2 == 1` |
| S12 | `mcp_server/server.py`, `LoopResult` | name the field `sent` instead of `queued` | `tests/integration/test_mcp_outbox.py::test_get_status_answers_the_row_the_counts_and_the_problems` | the `loop` object holds `queued` | a dict comparison failure naming `'sent': 1` against `'queued': 1` |
| S13 | `views.py`, `loop_status_lines` | put `sent` back in the reminders line | `tests/integration/test_loop_status.py::test_loop_status_lines[all-ok]` | `Reminders: ok, 3 queued` | `assert [...'Reminders: ok, 3 sent'...] == [...'Reminders: ok, 3 queued'...]` |
| S14 | `views.py`, `loop_status_lines` | append `", sent"` to the digest line again | `tests/integration/test_loop_status.py::test_loop_status_lines[all-ok]` | `Digest: ok, queued` | `assert [...'Digest: ok, sent'...] == [...'Digest: ok, queued'...]` |
| S15 | `mcp_server/server.py`, registration | register the two new tools with the write `changes` annotations | `tests/integration/test_mcp_outbox.py::test_it_lists_the_nine_tools_with_the_two_read_only_additions` | `(True, False, True, False)` | `assert (False, False, True, False) == (True, False, True, False)` |

## 4. Probe

Run `.venv/bin/python docs/verification/probe-04b.py` from the repository root. It is a given file: do not edit it. Every line must end in `ok`; the last line must be `FAILURES 0`. A stop at the probe's own `assert` lines, before its self-check prints `ok`, is the probe's fault: report it under "For the architect", not as a finding. It touches no network beyond 127.0.0.1, no Keychain and no real data folder.

The probe starts `docket run` as a real child process with real uvicorn, a throwaway `HOME` and data folder, an in-memory keychain and two free ports, with `DOCKET_DIGEST_TIME=00:00` in UTC so the digest slot has passed. **The child creates one task 60 hours overdue through its own store before it starts the service**, as `probe-05g.py` does, so the loop's first pass already has something to queue; nothing is sent in through the intake API, which `probe-04a.py` and `probe-05g.py` already cover. With a Hermes token it waits until the loop has queued **both** a post and a digest with no notifier, and requires: neither row claimed nor sent; `list_sends` answering exactly those two sends, the post with the task's title, `t1` and one of the five notice texts, the digest with its day, heading and the task's line; **no send carrying a `key`, `retry_key` or `request_key` field and neither stored key appearing anywhere in either raw body**; `get_status` reporting a `loop` object with a `queued` field and a queue of one post and one digest; the queue unchanged after both reads; the three lines on stdout ending in `Reminders are queued for Hermes to claim.`; and a clean SIGTERM with exit 0 and an empty stderr. Without a Hermes token it requires the `MCP is not served` line, nothing listening on the MCP port, **the loop queuing all the same**, and a clean SIGINT.

A failure reading `the child queued no notice and digest within 20 seconds` means the loop is not queuing with `notifier=None` (requirement 1 or 4), not that the probe waited too briefly: the task exists before the service starts, so the loop's **first** pass must queue it.

`docs/verification/probe-04a.py` and `probe-05g.py` still hold the old Discord line. They are frozen with their phases and are **not** rerun; a failure there is not a finding for this phase.

## 5. Searches

Each prints nothing. A match is a finding against the rule it names.

| # | Rule | Command |
|---|---|---|
| Q1 | no network code outside the listeners | `git grep --untracked -n -E 'import (socket\|ssl\|http\|urllib\|requests\|httpx)([^A-Za-z_]\|$)\|from (socket\|ssl\|http\|urllib\|requests\|httpx)([^A-Za-z_]\|$)' -- src` |
| Q2 | no output outside the CLI | `git grep --untracked -n -E 'print\(\|logging\|logger\|warnings\.warn' -- src ':!src/docket/cli.py'` |
| Q3 | time read only in clock.py, through the module | `git grep --untracked -n -E 'datetime\.now\|datetime\.utcnow\|date\.today\|time\.time\(\|from docket\.(clock\|ids) import' -- src ':!src/docket/clock.py'` |
| Q4 | no coverage or lint exclusions in this phase's modules | `git grep --untracked -n -E 'pragma: no cover\|noqa' -- src/docket/reminders.py src/docket/service.py src/docket/store.py src/docket/_store_posts.py src/docket/_store_digests.py src/docket/reads.py src/docket/mcp_server/server.py src/docket/views.py` |
| Q5 | no docket import inside a function (Phase 5c's rule) | `git grep --untracked -n -E '^[[:space:]]+(from\|import) docket' -- src/docket/reads.py src/docket/mcp_server/server.py src/docket/reminders.py src/docket/service.py src/docket/store.py src/docket/views.py` |
| Q6 | claiming, releasing and marking sent stay in the sender and the store | `git grep --untracked -n -E 'claim_posts\|claim_digest\|release_post\|release_digest\|mark_post_sent\|mark_digest_sent' -- src ':!src/docket/reminders.py' ':!src/docket/store.py' ':!src/docket/_store_posts.py' ':!src/docket/_store_digests.py'` |
| Q7 | the read side never touches a secret | `git grep --untracked -n -E '\.key\|secret\|token' -- src/docket/reads.py` |
| Q8 | no send's retry key is read in either new module | `git grep --untracked -n -E 'post\.key\|digest\.key\|claimed\.key\|send\.key' -- src/docket/reads.py src/docket/mcp_server/server.py` |
| Q9 | the claim expiry is not re-expressed outside the sender and the store | `git grep --untracked -n -E 'CLAIM_MINUTES\|stale_before' -- src ':!src/docket/reminders.py' ':!src/docket/store.py' ':!src/docket/_store_posts.py' ':!src/docket/_store_digests.py'` |
| Q10 | no Discord text survives | `git grep --untracked -n -E 'Discord\|discord' -- src` |
| Q11 | no schema change in this phase's modules | `git grep --untracked -n -E 'ALTER TABLE\|CREATE TABLE\|MIGRATION_9' -- src/docket/_store_posts.py src/docket/_store_digests.py src/docket/reads.py src/docket/mcp_server/server.py` |
| Q12 | no new id allocation | `git grep --untracked -n -E 'ids\.new_id' -- src/docket/reads.py src/docket/mcp_server/server.py src/docket/views.py src/docket/service.py` |

(In the table, `\|` is a `|` in the command.)

Q7 and Q8 are the two that pin the architect's decision that no retry key reaches Hermes in this phase. Both look for an attribute access, so the `sorted(key=...)` the digest ordering needs matches neither, and the `request_key` arguments of the five existing write tools match neither.

Q10 is requirement 13's only gate: a docstring has no behaviour, so it gets no spot check. Before this phase Q10 matched `src/docket/notifier.py:3`, a Phase 3d docstring promising a Discord implementation of `Notifier`; requirement 13 replaces those two lines with the exact text the spec gives, and Q10 must then print nothing. A match anywhere under `src` is a finding; a `notifier.py` docstring reworded differently from the spec's text is a finding too, because the spec gives it verbatim.

## 6. Reasonable variations

These are correct even though the spec does not spell them out:

- Writing the queue-only branch as an early `return` inside `_send_due`, a guard around the claim-and-send block, or a small private helper, as long as no claim happens and the count is the posts queued.
- Writing `send_digest`'s queue-only path as a separate branch or as the existing path with the claim skipped, as long as the emptiness check still marks the day's digest sent and the return is `True` only for a digest queued this pass.
- Keeping `service.py`'s loop thread construction where it is or moving it above the MCP block, as long as the three lines keep their order and the thread is still joined in the `finally`.
- Naming the new SQL functions' local variables anything; repeating the posts `EXISTS` clause or lifting it into a private constant in `_store_posts.py`, as long as `select_unsent` keeps its own behaviour.
- Decoding `queued_posts` and `queued_digests` through the existing private row decoders, or through new private helpers that call them.
- Any order of the fields inside `QueuedSend`, `SendResult`, `LoopResult`, `QueueResult`, `ProblemResult` and `StatusResult`, and any extra private helper that builds them; pydantic equality and the tests compare by name.
- Returning `reads.queued_sends`'s answer as a tuple built by `sorted(...)`, a merge, or two lists concatenated and sorted, as long as the order is `queued_at`, then `digest` before `post`, then the number.
- Giving `reads.POST` and `reads.DIGEST` a `Literal` type, a plain `str` annotation or none.
- Extra behaviour tests in `tests/integration/test_reads_outbox_more.py`.

## 7. Verdict

Write `docs/reviews/phase-04b-outbox-reads.md` in the form `docs/phase-conventions.md` gives (`# Review: Phase 4b`), then run `.venv/bin/python scripts/check_reports.py --phase 4b`; it must print `Reports OK.`
