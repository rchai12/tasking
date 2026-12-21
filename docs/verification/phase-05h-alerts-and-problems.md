# Verification guide: Phase 5h (alerts and problems)

Spec: `docs/phases/phase-05h-alerts-and-problems.md`. Follow `docs/phase-conventions.md` ("For the verifier"). Never connect to Google, Microsoft Graph, the shared Discord service, Discord, the email service or Conductor, never read the Keychain, and never open the real data folder.

## 1. Coder ran

Stop with FAIL ("the coder did not run") if this is missing:

- `grep -c "^## Phase 5h: " docs/progress.md` prints `1`

Stop with FAIL ("the coder stopped") if that entry's first `Follow-ups` line starts with `Stopped:`, as "A stopped coder" in `docs/phase-conventions.md` says. With no entry, `git status --short` tells "the coder did not run" (no Scope path changed) from "the coder broke off without reporting" (Scope paths changed; name them under `For the architect`).

Stop with FAIL ("the baseline is not committed") if `git ls-files --error-unmatch docs/phases/phase-05h-alerts-and-problems.md tests/unit/test_problems.py tests/integration/test_queued_sends.py tests/e2e/test_cli_status_problems.py tests/e2e/test_cli_status.py docs/verification/probe-05h.py` fails: the diff gates can only be judged against a committed spec and given files. If the coder's work is already committed (a commit after the spec's, and a clean tree), judge every `git diff HEAD` gate against the spec's commit instead (`git log --diff-filter=A --format=%h -1 -- docs/phases/phase-05h-alerts-and-problems.md`), and the `git status --short` gate with `git diff <that commit> --name-status`.

## 2. Gates

Run each from the repository root, in this order: `.venv/bin/python scripts/accept.py --phase 5h --guide` runs them and the searches, one line each. Given test count: 44 new, plus 2 re-pinned.

| # | Command | Must show |
|---|---|---|
| G1 | `.venv/bin/python -m pytest --no-cov -q --ignore=tests/unit/test_problems.py --ignore=tests/integration/test_queued_sends.py --ignore=tests/e2e/test_cli_status_problems.py` | at least 2030 passed, 0 failed, 0 xfailed (before the phase this showed 2028 passed and 2 xfailed; the coder's `*_more.py` tests add to the count) |
| G2 | `.venv/bin/python scripts/check.py --first core` | last line `All checks passed.`; summary lists `tests (core): passed`; at least 2074 passed, 0 failed, 0 skipped, 0 xfailed |
| G3 | `.venv/bin/python -m pytest tests/unit/test_problems.py tests/integration/test_queued_sends.py tests/e2e/test_cli_status_problems.py tests/e2e/test_cli_status.py --no-cov -q` | at least `48 passed`, 0 failed |
| G4 | `.venv/bin/python -m coverage report --include=src/docket/problems.py,src/docket/domain.py,src/docket/store.py,src/docket/_store_posts.py,src/docket/_store_digests.py,src/docket/cli.py --fail-under=100`, right after `check.py` | exit 0, `TOTAL` at `100%` |
| G5 | `.venv/bin/python docs/verification/probe-05h.py` | every line ends in `ok`; last line `FAILURES 0` |
| G6 | `grep -c "^## Phase 5h: " docs/progress.md` | `1` |
| G7 | `.venv/bin/python scripts/check_reports.py --phase 5h` | `Reports OK.` |
| G8 | `git diff HEAD --stat -- docs/verification/probe-05h.py tests/notifier_cases.py tests/loop_cases.py tests/fakes.py tests/support.py tests/conftest.py tests/sections.toml docs/reviews AGENTS.md pyproject.toml scripts/check.py scripts/tooling_modules.txt src/docket/service.py src/docket/reminders.py src/docket/server.py src/docket/web.py src/docket/schema.py src/docket/_store_loop.py` | no output |
| G9 | `git diff HEAD --numstat -- tests/unit/test_problems.py tests/integration/test_queued_sends.py tests/e2e/test_cli_status_problems.py tests/e2e/test_cli_status.py` | `0	14`, `0	9`, `0	6` and `0	1` for those four paths (the markers, nothing else) |
| G10 | `git status --short` | only the Scope paths |
| G11 | `.venv/bin/python -m pip list --format=freeze \| wc -l` | `52` (no package is added) |
| G12 | `.venv/bin/python -c "import docket.problems, inspect; print(sorted(p for p in inspect.signature(docket.problems.find_problems).parameters))"` | `['now', 'queue', 'status']` |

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
| S1 | `problems.py`, `loop_stale` | compare with `>=` instead of `>` | `tests/unit/test_problems.py::test_loop_stale_is_the_one_staleness_rule[five]` | exactly 5 minutes is still running | `assert True is False` |
| S2 | `problems.py`, the reminders threshold | compare with `>` instead of `>=` | `tests/unit/test_problems.py::test_a_failing_reminders_half_is_a_problem_at_the_threshold[at]` | 30 passes is a problem | `assert () == (('reminders_failing', 30),)` |
| S3 | `problems.py`, the digest threshold | compare with `>` instead of `>=` | `tests/unit/test_problems.py::test_a_failing_digest_half_is_a_problem_at_the_threshold[at]` | 30 passes is a problem | `assert () == (('digest_failing', 30),)` |
| S4 | `problems.py`, the queue rule | report a queued send whenever one is waiting (drop the age comparison) | `tests/unit/test_problems.py::test_a_send_waiting_too_long_is_a_problem[exactly-fifteen]` | 15 minutes is not yet a problem | `assert ('sends_queued',) == ()` |
| S5 | `problems.py`, `find_problems` | return the problems reversed | `tests/unit/test_problems.py::test_every_problem_is_reported_in_one_fixed_order` | `PROBLEM_CODES` order | the codes come back in the opposite order |
| S6 | `problems.py`, the queue count | count only `queue.posts` | `tests/unit/test_problems.py::test_the_queued_problem_counts_posts_and_digests_together` | 3 | `assert ('sends_queued', 2, ...) == ('sends_queued', 3, ...)` |
| S7 | `views.py`, `problem_lines` | always write `sends` | `tests/unit/test_problems.py::test_each_problem_has_its_own_line[one-send]` | `1 send waiting since ...` | `assert ['Problems:', '- 1 sends waiting since Fri Nov 20 11:00 EST.'] == [...]` |
| S8 | `views.py`, `loop_status_lines` | decide `stale` as `False` instead of calling `problems.loop_stale` | `tests/e2e/test_cli_status.py::test_status_prints_the_stored_row[stale]` | `not running` after 5 minutes | the loop line says `running` |
| S9 | `_store_posts.py`, `select_unsent` | drop the `EXISTS` clause for a reminder that is not voided | `tests/integration/test_queued_sends.py::test_a_post_whose_reminders_are_all_voided_is_not_counted` | a dead post is not queued | `assert QueuedSends(posts=1, ...) == QueuedSends(posts=0, ...)` |
| S10 | `_store_digests.py`, `select_unsent` | drop `sent_at IS NULL` | `tests/integration/test_queued_sends.py::test_a_sent_digest_is_not_counted` | a sent digest is not queued | `assert QueuedSends(..., digests=1, ...) == QueuedSends(..., digests=0, ...)` |
| S11 | `store.py`, `queued_sends` | take the newest `queued_at` instead of the oldest | `tests/integration/test_queued_sends.py::test_the_oldest_waiting_send_is_the_one_reported` | the oldest instant | the instant 10 minutes ago, not 40 |
| S12 | `store.py`, `queued_sends` | use the stored text without the store's decoder | `tests/integration/test_queued_sends.py::test_a_bad_stored_post_time_is_refused` | `StoreError` | `Failed: DID NOT RAISE StoreError` |
| S13 | `cli.py`, `status` | print only the loop lines (drop the problem block) | `tests/e2e/test_cli_status_problems.py::test_a_stale_pass_is_reported_as_a_problem` | the block is printed | the stdout ends after `Digest: ok` |
| S14 | `domain.py` | set `FAILING_PASSES_ALERT = 29` | `tests/unit/test_problems.py::test_a_failing_reminders_half_is_a_problem_at_the_threshold[under]` | 29 is not a problem | `assert (('reminders_failing', 29),) == ()` |

## 4. Probe

Run `.venv/bin/python docs/verification/probe-05h.py` from the repository root. It is a given file: do not edit it. Every line must end in `ok`; the last line must be `FAILURES 0`. A stop at the probe's own `assert` lines, before its self-check prints `ok`, is the probe's fault: report it under "For the architect", not as a finding. It touches no network, Keychain or real data folder.

The probe plants stored state in a throwaway data folder through real child processes (`python -I -c`, so nothing from `tests/` is imported) and reads the real `docket status` back from its own stdout, with the real clock: a fresh pass prints the three stored lines and no block; a pass an hour old prints exactly the loop-stopped line and turns the loop line to `not running`; 29 failing passes print no block and 30 print the reminders line; a notice queued an hour ago is reported and one queued a minute ago is not; a stale pass with both halves failing, two skipped ids and an old notice prints exactly five problems in `PROBLEM_CODES` order; and a post row with a bad stored time makes the command exit 1 with `invalid stored post time: p1` on stderr, no stdout and no traceback. Its `oracle` check first proves the probe's own block reader on text the app never produced.

## 5. Searches

Each prints nothing, except Q8. A match is a finding against the rule it names.

| # | Rule | Command |
|---|---|---|
| Q1 | no network code | `git grep --untracked -n -E 'import (socket\|ssl\|http\|urllib\|requests\|httpx)([^A-Za-z_]\|$)\|from (socket\|ssl\|http\|urllib\|requests\|httpx)([^A-Za-z_]\|$)' -- src` |
| Q2 | no output outside the CLI | `git grep --untracked -n -E 'print\(\|logging\|logger\|warnings\.warn' -- src ':!src/docket/cli.py'` |
| Q3 | time read only in clock.py, through the module | `git grep --untracked -n -E 'datetime\.now\|datetime\.utcnow\|date\.today\|time\.time\(\|from docket\.(clock\|ids) import' -- src ':!src/docket/clock.py'` |
| Q4 | no coverage or lint exclusions in this phase's modules | `git grep --untracked -n -E 'pragma: no cover\|noqa' -- src/docket/problems.py src/docket/views.py src/docket/store.py src/docket/domain.py src/docket/_store_posts.py src/docket/_store_digests.py src/docket/cli.py` |
| Q5 | the problems module decides only, with no clock, notifier, thread or signal | `git grep --untracked -n -E 'clock\|notifier\|Notifier\|threading\|signal' -- src/docket/problems.py` |
| Q6 | no table, migration or alert store was added | `git grep --untracked -n -E 'CREATE TABLE\|ALTER TABLE\|MIGRATION_8\|alerts\|problems' -- src/docket/schema.py` |
| Q7 | staleness is decided in one place | `git grep --untracked -n -E 'timedelta\(minutes=domain\.LOOP_STALE_MINUTES\)' -- src/docket/views.py` |
| Q8 | the clock is still read once per command | `git grep --untracked -c 'clock.now()' -- src/docket/cli.py` prints `src/docket/cli.py:3` |

(In the table, `\|` is a `|` in the command.)

## 6. Reasonable variations

These are correct even though the spec does not spell them out:

- Building the problems with a list that is returned as a tuple, with a helper per kind, or with a table of code and predicate, as long as the order is `PROBLEM_CODES`.
- Rendering the lines with a mapping from code to a format string, a match statement or an if-chain in `views.problem_lines`.
- Counting the queue with `len()` on the rows `select_unsent` returns, or with a `COUNT(*)` in a second statement, as long as the ordering and the decoding stay in `Store` and the oldest instant is right.
- Keeping `QueuedSends` next to the other store records in any position in the file, and giving `Problem` its fields in any order after `code`, since the given tests build it by keyword.
- Private helpers inside the Scope modules, and extra behaviour tests in `*_more.py` files.
- Reading `loop_status()` before or after `queued_sends()`, as long as a `StoreError` from either still exits 1 and the clock is read once.

## 7. Verdict

Write `docs/reviews/phase-05h-alerts-and-problems.md` in the form `docs/phase-conventions.md` gives (`# Review: Phase 5h`), then run `.venv/bin/python scripts/check_reports.py --phase 5h`; it must print `Reports OK.`
