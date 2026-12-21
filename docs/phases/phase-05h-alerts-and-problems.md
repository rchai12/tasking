# Phase 5h: Alerts and problems

## Goal

Turn what the service already records into named problems the owner can read. `docket status` keeps its existing lines exactly and, when something is wrong, appends a `Problems:` block: the loop stopped, a half failing for 30 passes in a row, tasks skipped on a store error, and sends still waiting to go out. The store learns to count the notices and digests that are queued and unsent. Nothing is sent anywhere: these are local alerts, read when the owner runs the command. Sending a problem to Discord when it starts and when it is fixed waits for Stage 4; the pruning job is 5i and the launchd install 5j.

Sections: `core`. The `tooling` section runs in the full check.

Follow `docs/phase-conventions.md`. N is 2030, the tests the previous phase left passing.

Start: `.venv/bin/python -m pytest --no-cov -q --ignore=tests/unit/test_problems.py --ignore=tests/integration/test_queued_sends.py --ignore=tests/e2e/test_cli_status_problems.py` must show **at least 2028 passed and 2 xfailed**. The three ignored files are this phase's new given test files; the 2 xfailed are the two re-pinned cases of `tests/e2e/test_cli_status.py::test_status_prints_the_stored_row` (requirement 10). Phase 5g's start count drifted by one from its spec (`docs/progress.md:393`), so confirm the real baseline with this command before you write any code and report the number you saw in your progress entry.

## Facts

- `docket status` (`cli.py:155-162`) calls `_home()`, opens the store through `_store(settings)`, reads `clock.now()` **once**, reads `store.loop_status()` and prints each line of `views.loop_status_lines(found, home, now)`. It is the only caller of that view (`cli.py:161`).
- `views.loop_status_lines` (`views.py:191-204`) prints `Reminder loop: no pass recorded yet` with no row, else the loop line, `Reminders: {health}, {n} sent`, `Digest: {health}` plus `, sent`, and `Skipped tasks: ...` when `skipped` is non-empty. `_health` (`views.py:185-188`) gives `ok` or `failing for N pass(es)`. Staleness is `now - status.pass_at > timedelta(minutes=domain.LOOP_STALE_MINUTES)` (`views.py:194`; `domain.py:58`, value 5; exactly 5 minutes is still running, `docs/decisions.md:247`).
- `LoopStatus` (`store.py:126-133`) holds `pass_at`, `sent`, `digest`, `reminders_failures`, `digest_failures`, `skipped`. `Store.loop_status()` (`store.py:785-803`) returns it or `None`, raising `StoreError(STORED_LOOP_STATUS_MESSAGE)` on a bad row. The counts are consecutive failing passes, carried across restarts, and a skip counts against the reminders half (`reminders.next_status`, `reminders.py:160-171`).
- A loop thread that dies leaves no trace: `service._loop` drops every `Exception` (`service.py:62-63`), by design (`docs/decisions.md:253`, `docs/architecture.md:251`), so a stale `loop_status` row is the only evidence and this phase does not change `service.py`.
- A notice waits in `posts` and a digest in `digests`. Unsent means `sent_at IS NULL`; a post is only still live while one of its reminders is not voided, which is the `EXISTS` clause `_store_posts._CLAIMABLE` already uses (`_store_posts.py:27-34`). A `NotifierError` releases the claim and the same key is retried next pass (`reminders.py:50-56`, `:115-119`); there is no attempt counter and no `last_error` column anywhere.
- `posts` and `digests` refuse `DELETE` and refuse `UPDATE` of their contents, including `queued_at` (`schema.py:190-206`, `:227-239`); `INSERT` is allowed, and `PRAGMA foreign_keys` is ON (`store.py:244`).
- The store decodes a stored instant with `_utc(value, label, identifier)` (`store.py:184-193`), which raises `invalid stored {label}: {identifier}`. The existing labels are `post time` (`store.py:749`) and `digest time` (`store.py:883`), and `queued_at` is `NOT NULL`, so `_task_from` casts rather than branching on `None` (`store.py:610`).
- `docs/architecture.md:82` plans `alerts` and `problems` tables for Stage 5 "as in the email service: each problem once when it starts and once when it is fixed"; `:205` sets the local alert at 15 minutes of send failures; `:249` says `docket status` shows the last loop time, queued sends and open problems. Nothing can be sent before Stage 4 brings the notifier.
- `tests/e2e/test_cli_status.py` asserts the **whole** stdout of `docket status` in all three of its tests (`:33-37`, `:68`, `:75-79`), so any added line changes them.

## Owner's decisions

- **2026-12-21, in answer to this phase's questions:**
  1. Problems are computed when `docket status` runs. No migration 8 and no new table; the `alerts` and `problems` tables, and the start/fix notices, wait for Stage 4.
  2. Five kinds are reported: the loop not running, the reminders half failing, the digest half failing, tasks skipped on a store error, and sends queued and unsent with the oldest one's age. The calendar queue, the EventKit helper and "Discord unreachable" as such stay out.
  3. "The loop thread ended" is derived from the stale `loop_status` row alone. `service.py` is unchanged.
  4. `domain.FAILING_PASSES_ALERT = 30` (both halves) and `domain.QUEUE_STALE_MINUTES = 15`.
  5. The existing four status lines stay byte-for-byte, and the `Problems:` block is appended only when at least one problem is open.
  6. The new store reads for queued posts and digests are in scope, with their SQL in `_store_posts.py` and `_store_digests.py`.
  7. `docket status` exits 0 whatever the problems; exit 1 stays for a settings or store error only.
  8. Local alerts only: nothing is sent, no notifier call, no fixed-notice.
  9. The architect writes the given tests and `probe-05h.py`.

## Architect's decisions

- **Deciding and showing are separate.** `docket.problems` decides what is wrong from stored state and `docket.views` turns each problem into a line, so the thresholds are testable without text and the text without a store. `problems` imports no clock: `docket status` passes `now`.
- **One staleness rule.** `problems.loop_stale` holds it, and `views.loop_status_lines` calls that instead of comparing again, so the 5f line and the 5h problem can never disagree. The 5f output is unchanged.
- **A problem carries numbers, never text.** `Problem` holds a code plus the count, the ids and the instant its line needs; the sentences live in `views`. This keeps error text constant and keeps titles out of the output: only task ids, counts and times are ever shown.
- **A queued send is a problem by age, not by count.** Every send is briefly queued inside a pass, so only a send waiting longer than `QUEUE_STALE_MINUTES` is wrong. That is the 15 minutes `docs/architecture.md:205` names, reached here without a notifier.
- **A dead post is not a queued send.** A post whose reminders are all voided (the task ended) will never be sent and is not counted, the same liveness rule the claim already uses. An unsent digest is counted on its own, since `send_digest` marks an emptied digest sent.
- **Both thresholds are counted in passes or minutes, not in a new clock read.** `Store.queued_sends()` reads no clock and takes no argument; `docket status` keeps its single `clock.now()`.
- **One departure from the owner's answer 5, which the owner should confirm.** I told the owner only the stale case of `test_status_prints_the_stored_row` would change. That was wrong: its planted row names a skipped task (`'["t4"]'`), so under decision 2 **both** of its cases gain a problem line. Both are therefore re-pinned in the given file, behind one marker. The alternative was to drop the skipped-tasks problem or to make it depend on `reminders_failures` as well, which decision 2 rules out. The file's other two tests are untouched.

## Requirements

Each number is an acceptance criterion, cited as AC-n.

1. **Thresholds.** `src/docket/domain.py` gains `FAILING_PASSES_ALERT = 30` and `QUEUE_STALE_MINUTES = 15`, next to `LOOP_STALE_MINUTES`. No other value in `domain.py` changes.
2. **The queue record.** `src/docket/store.py` gains a frozen dataclass `QueuedSends` with exactly the fields `posts: int`, `digests: int`, `oldest_queued_at: datetime | None`, in that order.
3. **The queue read.** `Store.queued_sends() -> QueuedSends` counts, with no argument and no clock read: `posts`, the unsent posts (`sent_at IS NULL`) that still have at least one reminder whose `voided_at IS NULL`; `digests`, the unsent digests (`sent_at IS NULL`); and `oldest_queued_at`, the earliest `queued_at` of those rows across both tables, or `None` when there are none. Its SQL is `_store_posts.select_unsent(connection)` and `_store_digests.select_unsent(connection)`, each returning `number` and `queued_at` for its unsent rows, ordered by `queued_at` then `number`; neither module decodes a value or opens a transaction.
4. **A bad stored time is refused.** `queued_sends()` decodes each `queued_at` through the store's existing decoder, so a post row raises `StoreError("invalid stored post time: p<number>")` and a digest row `StoreError("invalid stored digest time: d<number>")`, naming only the row.
5. **The problems module.** A new `src/docket/problems.py`, listed in `scripts/critical_modules.txt`, with:
   - `PROBLEM_CODES: tuple[str, ...] = ("loop_stopped", "reminders_failing", "digest_failing", "tasks_skipped", "sends_queued")`;
   - a frozen dataclass `Problem` with `code: str`, `count: int = 0`, `ids: tuple[str, ...] = ()`, `at: datetime | None = None`;
   - `loop_stale(status: LoopStatus, now: datetime) -> bool`, true exactly when `now - status.pass_at > timedelta(minutes=domain.LOOP_STALE_MINUTES)`, so 5 minutes is still running and 5 minutes and a second is not;
   - `find_problems(status: LoopStatus | None, queue: QueuedSends, now: datetime) -> tuple[Problem, ...]`.
   It reads no clock, opens no store and holds no sentence.
6. **What counts as a problem.** `find_problems` returns one `Problem` per open problem, in `PROBLEM_CODES` order, and `()` when nothing is wrong:
   - `loop_stopped` when `status` is not `None` and `loop_stale(status, now)`;
   - `reminders_failing`, with `count = status.reminders_failures`, when that count is `>= domain.FAILING_PASSES_ALERT`;
   - `digest_failing`, with `count = status.digest_failures`, under the same rule;
   - `tasks_skipped`, with `ids = status.skipped`, when `status.skipped` is non-empty;
   - `sends_queued`, with `count = queue.posts + queue.digests` and `at = queue.oldest_queued_at`, when `queue.oldest_queued_at` is not `None` and `now - queue.oldest_queued_at > timedelta(minutes=domain.QUEUE_STALE_MINUTES)`.
   With `status` `None` no loop problem is reported; the queue is judged on its own either way.
7. **The lines.** `views.problem_lines(found: tuple[Problem, ...], home: str, now: datetime) -> list[str]` returns `[]` for no problems, else `"Problems:"` followed by one `- ` line per problem, in the order given:
   - `- The reminder loop is not running.`
   - `- Reminders have failed for {count} passes.`
   - `- The digest has failed for {count} passes.`
   - `- Tasks skipped on a store error: {ids joined by ", "}.`
   - `- {count} send waiting since {when(at, home, now)}.`, with `sends` in place of `send` when `count` is not 1.
   No line carries a title, a path or the text of an exception.
8. **One staleness rule.** `views.loop_status_lines` decides `not running` by calling `problems.loop_stale`, not by comparing the times itself. Its output is unchanged in every state, so every Phase 5f test still passes.
9. **The command.** `docket status` reads `clock.now()` exactly once, then `store.loop_status()` and `store.queued_sends()` in the same open store, and prints `views.loop_status_lines(...)` followed by `views.problem_lines(problems.find_problems(...), home, now)`. With no problem it prints exactly what it printed before. It exits 0 in every loop and queue state, including with problems open; a `ConfigError` or `StoreError` still prints its message to stderr and exits 1, as now. `problems` is reached through the module (`problems.find_problems`), so a test can replace it in one place.
10. **Given markers.** `tests/unit/test_problems.py` carries 14 strict `xfail` markers, `tests/integration/test_queued_sends.py` 9, `tests/e2e/test_cli_status_problems.py` 6 and `tests/e2e/test_cli_status.py` 1, each with the reason `Phase 5h given test: remove this marker`, one line each. Delete all 30 once requirements 1 to 9 are done, and change nothing else in those files. A strict marker on a passing test fails the run, so `check.py` tells you when. Then append the progress entry for `## Phase 5h: Alerts and problems (YYYY-MM-DD)` at the end of `docs/progress.md`.
11. **Same answers everywhere else.** `docket run`, `docket serve`, the API, the loop, the reminder and digest rules, the schema and every stored row are unchanged. No migration is added. Nothing is sent and no notifier is called. Every existing test passes unchanged except the two re-pinned cases of requirement 10.

## Given files

Already committed with this spec; never change them, except the markers of requirement 10.

| File | What it is |
|---|---|
| `tests/unit/test_problems.py` | Tests for `problems.find_problems`, `problems.loop_stale` and `views.problem_lines` |
| `tests/integration/test_queued_sends.py` | Tests for `Store.queued_sends()` against a real store |
| `tests/e2e/test_cli_status_problems.py` | Tests for the `Problems:` block of `docket status` |
| `tests/e2e/test_cli_status.py` | Re-pinned: `test_status_prints_the_stored_row` now expects the block too |
| `docs/verification/probe-05h.py` | The verifier's probe |

The given tests check that:

- nothing is wrong with a healthy row, with no row at all, or with an empty queue;
- 5 minutes since the last pass is still running and 6 minutes is the loop stopped, by `find_problems` and by `loop_stale`;
- 29 failing passes are not yet a problem and 30 and 31 are, for each half on its own;
- skipped ids become a problem that names them;
- a send waiting exactly 15 minutes is not a problem and 16 minutes is, counting posts and digests together and reporting the oldest instant;
- every problem together comes out in `PROBLEM_CODES` order;
- each code renders its own line, with `send` for one and `sends` for three, and the block starts with `Problems:`;
- `queued_sends()` counts an unsent post and an unsent digest, leaves out a sent post, a sent digest and a post whose reminders are all voided, reports the oldest of a mixed queue, and refuses a bad stored post or digest time by naming only the row;
- `docket status` prints no block when all is well, one line for a stale pass, a line for each half only at the threshold, a line for skipped tasks, a line for a send waiting 30 minutes, and all five together in order, exiting 0 every time.

Given test count: **44** new (`test_problems.py`: 14 functions, 26 tests; `test_queued_sends.py`: 9 functions, 9 tests; `test_cli_status_problems.py`: 6 functions, 9 tests), plus the **2** re-pinned tests of `tests/e2e/test_cli_status.py`. Before you start, the three new files cannot be imported (they are ignored by the Start command) and the re-pinned file shows 2 xfailed with its other 2 tests passing.

## Tests to write

None are required: the given tests and the probe cover requirements 1 to 9 and every line and branch they add. If a private helper you add has a branch they miss, cover it in a new `tests/unit/test_problems_more.py` or `tests/integration/test_queued_sends_more.py`, never by changing a given test.

## Scope

| Path | Change |
|---|---|
| `src/docket/problems.py` | create: requirements 5 and 6 |
| `src/docket/domain.py` | edit: requirement 1 |
| `src/docket/store.py` | edit: requirements 2, 3 and 4 |
| `src/docket/_store_posts.py` | edit: `select_unsent` (requirement 3) |
| `src/docket/_store_digests.py` | edit: `select_unsent` (requirement 3) |
| `src/docket/views.py` | edit: requirements 7 and 8 |
| `src/docket/cli.py` | edit: requirement 9 |
| `scripts/critical_modules.txt` | edit: add `problems.py` |
| `tests/unit/test_problems.py` | delete the 14 markers only |
| `tests/integration/test_queued_sends.py` | delete the 9 markers only |
| `tests/e2e/test_cli_status_problems.py` | delete the 6 markers only |
| `tests/e2e/test_cli_status.py` | delete the 1 marker only |
| `tests/unit/test_problems_more.py`, `tests/integration/test_queued_sends_more.py` | create, only if you need them |
| `docs/progress.md` | append your entry |

## Out of scope

- Any `alerts` or `problems` table, any migration, and any record that a problem started or was fixed (Stage 4).
- Sending anything: no notifier call, no Discord message, no "fixed" notice, no new notifier state.
- Any change to `service.py`, `reminders.py`, `server.py`, `web.py`, `schema.py` or the MCP server; no watcher thread, no restart of a dead loop thread.
- Calendar-queue, EventKit and token problems (Stages 7 and 8); the pruning job (5i); the launchd install (5j).
- A new flag, option or output format for `docket status` (no `--json`, no `--problems`), a non-zero exit for an open problem, and any change to the four existing status lines.
- Any change to a given file beyond the markers, to `AGENTS.md` or to the design docs.

## Rules that bite

- **Nothing leaves the machine**: this phase opens no socket and calls no notifier. `docket status` reads the store and prints.
- **Error messages are constant text plus identifiers**: the new store errors name only `p<number>` or `d<number>`; a problem line carries only counts, task ids and a formatted time, never a title or an exception's text.
- **Time from one place**: `problems.py` and `store.py` read no clock; `docket status` reads `clock.now()` exactly once, through the module. The given tests pass exactly one moment per command, so a second read raises `StopIteration`.
- **Decode without an uncoverable branch**: `queued_at` is `NOT NULL`, so cast the decoder's result as `_task_from` does (`store.py:610`) instead of branching on `None`, which no test could reach.
- **Critical modules**: `problems.py` (once listed), `domain.py`, `store.py`, `_store_posts.py` and `_store_digests.py` are critical; every line and branch is covered, with no `pragma: no cover`.
- **Table modules stay dumb**: `select_unsent` runs one `SELECT` with bound parameters and returns rows; the counting, the ordering decision and the decoding stay in `Store`.
- If you stop before finishing, still write the progress entry with a `Stopped:` first follow-up (`docs/phase-conventions.md`, "When you stop").
- Commands start with `.venv/bin/python`; no bare `python3`, `pytest` or `ruff`.

## Acceptance

| Command | Must show |
|---|---|
| `.venv/bin/python -m pytest --no-cov -q --ignore=tests/unit/test_problems.py --ignore=tests/integration/test_queued_sends.py --ignore=tests/e2e/test_cli_status_problems.py` (before you start) | at least `2028 passed`, `2 xfailed`, 0 failed |
| `.venv/bin/python scripts/check.py --first core` | last line `All checks passed.`; summary lists `tests (core): passed`; at least 2074 passed, 0 failed, 0 skipped, 0 xfailed |
| `.venv/bin/python -m pytest tests/unit/test_problems.py tests/integration/test_queued_sends.py tests/e2e/test_cli_status_problems.py tests/e2e/test_cli_status.py --no-cov -q` | at least `48 passed` |
| `.venv/bin/python -m coverage report --include=src/docket/problems.py,src/docket/domain.py,src/docket/store.py,src/docket/_store_posts.py,src/docket/_store_digests.py,src/docket/cli.py --fail-under=100`, right after `check.py` | exit 0, `TOTAL` at `100%` |
| `.venv/bin/python docs/verification/probe-05h.py` | last line `FAILURES 0` |
| `grep -c "^## Phase 5h: " docs/progress.md` | `1` |
| `.venv/bin/python scripts/check_reports.py --phase 5h` | `Reports OK.` |
| `git diff HEAD --stat -- docs/verification/probe-05h.py tests/notifier_cases.py tests/loop_cases.py tests/fakes.py tests/support.py tests/conftest.py tests/sections.toml docs/reviews AGENTS.md pyproject.toml scripts/check.py scripts/tooling_modules.txt src/docket/service.py src/docket/reminders.py src/docket/server.py src/docket/web.py src/docket/schema.py src/docket/_store_loop.py` | no output |
| `git diff HEAD --numstat -- tests/unit/test_problems.py tests/integration/test_queued_sends.py tests/e2e/test_cli_status_problems.py tests/e2e/test_cli_status.py` | `0	14`, `0	9`, `0	6` and `0	1` for those paths, in that order (the markers, nothing else) |
| `git status --short` | only the Scope paths |

### Searches

Each prints nothing.

```zsh
git grep --untracked -n -E 'import (socket|ssl|http|urllib|requests|httpx)([^A-Za-z_]|$)|from (socket|ssl|http|urllib|requests|httpx)([^A-Za-z_]|$)' -- src
git grep --untracked -n -E 'print\(|logging|logger|warnings\.warn' -- src ':!src/docket/cli.py'
git grep --untracked -n -E 'datetime\.now|datetime\.utcnow|date\.today|time\.time\(|from docket\.(clock|ids) import' -- src ':!src/docket/clock.py'
git grep --untracked -n -E 'pragma: no cover|noqa' -- src/docket/problems.py src/docket/views.py src/docket/store.py src/docket/domain.py src/docket/_store_posts.py src/docket/_store_digests.py src/docket/cli.py
git grep --untracked -n -E 'clock|notifier|Notifier|threading|signal' -- src/docket/problems.py
git grep --untracked -n -E 'CREATE TABLE|ALTER TABLE|MIGRATION_8|alerts|problems' -- src/docket/schema.py
git grep --untracked -n -E 'timedelta\(minutes=domain\.LOOP_STALE_MINUTES\)' -- src/docket/views.py
```

One search names its lines instead of printing nothing:

```zsh
git grep --untracked -c 'clock.now()' -- src/docket/cli.py
```

It must print `src/docket/cli.py:3`: the three commands that read the clock today still read it once each, `status` included.
