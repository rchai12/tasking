# Verification guide: Phase 4c (claiming and acknowledging sends)

Read `docs/phases/phase-04c-claim-and-acknowledge.md` first; its numbered requirements are the acceptance criteria, cited below as `AC-1` to `AC-14`. Judge code by what it does, not by how it is written (`docs/phase-conventions.md`, "For the verifier").

## 1. Coder ran

Check `docs/progress.md` holds exactly one `## Phase 4c:` entry and read it before anything else. If its first `Follow-ups` line starts with `Stopped:`, write the FAIL report that `docs/phase-conventions.md` prescribes for a stopped coder and stop there.

Stop with FAIL ("the baseline is not committed") if `git ls-files --error-unmatch docs/phases/phase-04c-claim-and-acknowledge.md tests/integration/test_send_lookups.py tests/integration/test_claiming_sends.py tests/integration/test_mcp_claims.py docs/verification/probe-04c.py` fails: the diff gates can only be judged against a committed spec and given files. If the coder's work is already committed (a commit after the spec's, and a clean tree), judge every `git diff HEAD` gate against the spec's commit instead (`git log --diff-filter=A --format=%h -1 -- docs/phases/phase-04c-claim-and-acknowledge.md`), and the `git status --short` gate with `git diff <that commit> --name-status`.

## 2. Gates

Run each from the repository root, in this order: `.venv/bin/python scripts/accept.py --phase 4c --guide` runs them and the searches, one line each. Given test count: 37. The spec's Start count was derived by arithmetic from N = 2263, not by running pytest: in G1 and G2 judge the **sum**, and treat a different split with the right sum as a note, not a finding. N is 2263, not 4b's 2262, because one of the five re-pins adds a parametrize case (`CLAIM_MINUTES` in `test_import_direction.py`) instead of converting a passing test; a first verification run of this package measured the Start line as `2258 passed, 5 xfailed`, and the counts below are the corrected ones.

| # | Command | Must show |
|---|---|---|
| G1 | `.venv/bin/python -m pytest --no-cov -q --ignore=tests/integration/test_send_lookups.py --ignore=tests/integration/test_claiming_sends.py --ignore=tests/integration/test_mcp_claims.py` | at least 2263 passed, 0 failed, 0 xfailed (the 42 markers are gone, so the 4 converted tests and the one added case all pass) |
| G2 | `.venv/bin/python scripts/check.py --first core` | last line `All checks passed.`; summary lists `tests (core): passed`; at least 2300 passed (N 2263 + 37 given), 0 failed, 0 skipped, 0 xfailed; no warnings summary; every line of the `Sections:` table shows 0 failed |
| G3 | `.venv/bin/python -m pytest tests/integration/test_send_lookups.py tests/integration/test_claiming_sends.py tests/integration/test_mcp_claims.py --no-cov -q` | `37 passed` |
| G4 | `.venv/bin/python -m coverage report --include=src/docket/sends.py,src/docket/reads.py,src/docket/store.py,src/docket/domain.py,src/docket/reminders.py,src/docket/mcp_server/server.py --fail-under=100`, right after G2 on the data it left | exit 0, `TOTAL` at `100%`. A `pragma: no cover` anywhere in those files is a finding (AC-13) |
| G5 | `.venv/bin/python docs/verification/probe-04c.py` | every line ends in `ok`; last line `FAILURES 0` |
| G6 | `grep -c "^## Phase 4c: " docs/progress.md` | `1` |
| G7 | `.venv/bin/python scripts/check_reports.py --phase 4c` | `Reports OK.` |
| G8 | `.venv/bin/python -m pip list --format=freeze | wc -l` | the same count as before (52 when Phase 5g measured it): no package added |
| G9 | `git diff HEAD --stat --` the spec's "must not change" list (probes 04a, 04b, 04c, 05g; `tests/fakes.py`, `support.py`, `conftest.py`, `sections.toml`, `mcp_cases.py`, `notifier_cases.py`, `test_queued_sends.py`, `test_reads_outbox.py`, `test_queue_only_loop.py`, `test_reminder_sending.py`, `test_isolated_passes.py`; `docs/reviews`, `AGENTS.md`, `pyproject.toml`, `scripts/check.py`; `cli.py`, `mcp_http.py`, `problems.py`, `schema.py`, `config.py`, `service.py`, `views.py`, `core.py`, `writes.py`, `notifier.py`) | no output |
| G10 | `git diff HEAD --numstat -- src/docket/reminders.py` | `1	3`, or `1	2`. Read the diff in full: only the `from docket.domain import ...` line and the deleted `CLAIM_MINUTES = 5` may appear. Any other changed line in that file is a finding (AC-1, AC-12) |
| G11 | `git diff HEAD --numstat -- scripts/critical_modules.txt` | `1	0`, and the added line is `sends.py` (AC-13) |
| G12 | `git diff HEAD --numstat -- tests/integration/test_send_lookups.py tests/integration/test_claiming_sends.py tests/integration/test_mcp_claims.py` | `0	8`, `0	20`, `0	9` for those files, in that order; read each diff and confirm it removes marker lines only |
| G13 | `git diff HEAD --numstat -- tests/integration/test_mcp_outbox.py tests/integration/test_mcp_http.py tests/integration/test_mcp_edits.py tests/integration/test_import_direction.py` | `0	1`, `0	2`, `0	1`, `1	3` for those files, in that order (`1	1` is also right for the last if the block is left exploded). `test_import_direction.py`'s marker is a `marks=` argument inside a three-line `pytest.param`, so removing it leaves one line where three stood; read that diff and require that the `CLAIM_MINUTES` case survives as a case of the same parametrize and that nothing else in the file moved |
| G14 | `git status --short` | only the Scope table's paths (6 under `src/`, `scripts/critical_modules.txt`, 7 test files, `docs/progress.md`) |

## 3. Spot checks

One line each, in a copy of the module outside the repository (`scripts/spot_check.py` does the copying, the run and the restore). Run the deciding test with `-q --tb=line` and confirm it fails with the "Broken" value.

| # | Module | One-line change | Deciding test | Correct | Broken |
|---|---|---|---|---|---|
| S1 | `domain.py` | `CLAIM_MINUTES = 5` → `= 6` | `test_send_lookups.py::test_the_claim_window_is_five_minutes_and_lives_in_the_domain` | `5` | `assert 6 == 5` |
| S2 | `reminders.py` | add `CLAIM_MINUTES = 7` after the imports, shadowing the imported name | `test_import_direction.py::test_moved_names_stay_reachable_from_reminders[CLAIM_MINUTES-domain]` | the two names are the same object | `assert 7 is 5` |
| S3 | `store.py`, `post` | `_row_number("p", post_id)` → `_row_number("d", post_id)` | `test_send_lookups.py::test_an_id_that_names_no_send_is_not_found` | `store.post("d1") is None` | a `Post` is answered for `d1` |
| S4 | `store.py`, `digest_by_id` | `_row_number("d", digest_id)` → `_row_number("p", digest_id)` | the same test | `store.digest_by_id("p1") is None` | a `DailyDigest` is answered for `p1` |
| S5 | `reads.py`, `send_order` | swap the kind ranks (`0` for a post, `1` for a digest) | `test_reads_outbox.py::test_sends_sort_by_time_then_kind_then_number` (Phase 4b's, still present) | `[p2, d1, d2, p1]` | the same-instant pair comes back `p1` before `d2` |
| S6 | `sends.py`, `claim_sends` | delete the `store.queued_digests()` loop, claiming posts only | `test_claiming_sends.py::test_a_queued_digest_is_claimed_with_its_key_and_its_lines` | one claimed digest with its key | `assert [] == ['k-synthetic-retry-4c']` |
| S7 | `sends.py`, `claim_sends` | `overdue_before=now - timedelta(minutes=reminder_plan.LATE_MINUTES[-1])` → `overdue_before=now` | `test_claiming_sends.py::test_a_digest_whose_task_is_not_long_enough_overdue_is_not_claimed` | `()` | a digest for a task one hour overdue is claimed |
| S8 | `sends.py`, `claim_sends` | `stale_before=now - timedelta(minutes=domain.CLAIM_MINUTES)` → `stale_before=now` | `test_claiming_sends.py::test_a_claim_another_run_still_holds_is_left_alone` | `()`, and `claimed_at` still the older instant | the claim another run holds is taken |
| S9 | `mcp_server/server.py` | add `key` to `SendResult` (or answer a `ClaimedSendResult` from `list_sends`) | `test_mcp_claims.py::test_list_sends_still_carries_no_key_after_a_claim` | no field whose name contains `key` | the stored key appears in `list_sends` |
| S10 | `sends.py`, `acknowledge` | drop the `sent_at is None` guard: always mark sent and answer `changed=True` | `test_claiming_sends.py::test_acknowledging_a_sent_send_again_changes_nothing` | `changed` `False` the second time | `assert (True, ...) == (False, ...)` |
| S11 | `sends.py`, `acknowledge` | refuse when `claimed_at is None` | `test_claiming_sends.py::test_acknowledge_accepts_a_send_that_was_never_claimed` | `changed=True`, `claimed_at=None`, `sent_at=now` | `SendRefused` is raised |
| S12 | `sends.py`, `report_failed` | `sent_at is None and claimed_at is not None` → `claimed_at is not None` | `test_claiming_sends.py::test_report_failed_on_a_sent_send_changes_nothing` | `changed` `False`, the claim and `sent_at` kept | the claim of a sent send is cleared |
| S13 | `sends.py`, the key check | compare case-insensitively (`found.key.lower() != key.lower()`) | `test_claiming_sends.py::test_acknowledge_refuses_a_wrong_key_and_changes_nothing` | both wrong keys refused | the upper-case key is accepted |
| S14 | `sends.py` | swap the two codes in the two refusals | `test_mcp_claims.py::test_report_failed_refuses_an_id_that_names_no_send` | `: unknown_send` | `: wrong_key` |
| S15 | `mcp_server/server.py` | `claim_sends`'s `idempotent_hint=False` → `True` | `test_mcp_claims.py::test_it_lists_the_twelve_tools_with_the_three_send_tools` | `(False, False, False, False)` | `(False, False, True, False)` |
| S16 | `mcp_server/server.py` | change one word of `INSTRUCTIONS` | the same test, and `test_mcp_edits.py::test_it_lists_the_two_edit_tools_with_the_write_hints` | the exact string of AC-11 | the changed string |

S7 and S8 are the two rows that pin the claim's two thresholds; S9 is the one that pins that 4b's promise ("no key in `list_sends`") survives a phase that introduces keys. If a row's mutation does **not** fail its deciding test, that is a finding against the spec, not against the coder: say so in `For the architect`.

## 4. Probe

`docs/verification/probe-04c.py` starts `docket run` as a real child process with real uvicorn, a throwaway `HOME` and data folder, an in-memory keychain and two free ports, with `DOCKET_DIGEST_TIME=00:00` in UTC. **The child creates one task 60 hours overdue through its own store before it starts the service**, as `probe-04b.py` does, so the loop's first pass queues both a notice and the day's digest. It then requires, over the real HTTP transport as Hermes:

- `claim_sends` answers exactly two sends, one post and one digest, each carrying **the key the loop stored** in `posts.key`/`digests.key`, with `claimed_at` set, the post's title and task id, and the digest's one line;
- both rows are claimed and still unsent in SQLite, and a second `claim_sends` answers `{"sends": []}`;
- `list_sends` still carries no field whose name contains `key`, and neither stored key appears anywhere in its raw body;
- `acknowledge` with the post's id and key answers `changed` true with a `sent_at`, a second call answers `changed` false with the same `sent_at`, and the row is marked sent;
- `report_failed` with the digest's id and key answers `changed` true with `claimed_at` null, and the row is back to unclaimed and unsent;
- a wrong key is refused `wrong_key` and `p999` is refused `unknown_send`;
- a clean SIGTERM with exit 0, an empty stderr and the three expected lines.

Its second check requires that `claim_sends` called with a wrong bearer token, and with none, answers **401** and leaves both rows unclaimed and unsent, then stops the child cleanly with SIGINT.

The five-minute expiry is deliberately not probed (a real child would need a five-minute wait); `test_send_lookups.py` and `test_claiming_sends.py` prove it at the store and at the module. A failure reading `queued no notice and digest within 20 seconds` means the loop is not queuing, not that the probe waited too briefly: the task exists before the service starts, so the first pass must queue it.

## 5. Searches

Each must print nothing. They are the spec's "Searches" block, Q1 to Q12 in that order.

| # | What it proves | Command |
|---|---|---|
| Q1 | no outbound client is imported | `git grep --untracked -n -E 'import (socket\|ssl\|http\|urllib\|requests\|httpx)([^A-Za-z_]\|$)\|from (socket\|ssl\|http\|urllib\|requests\|httpx)([^A-Za-z_]\|$)' -- src` |
| Q2 | no print, log or warning outside the CLI | `git grep --untracked -n -E 'print\(\|logging\|logger\|warnings\.warn' -- src ':!src/docket/cli.py'` |
| Q3 | time comes only from `clock` | `git grep --untracked -n -E 'datetime\.now\|datetime\.utcnow\|date\.today\|time\.time\(\|from docket\.(clock\|ids) import' -- src ':!src/docket/clock.py'` |
| Q4 | no coverage or lint escape | `git grep --untracked -n -E 'pragma: no cover\|noqa' -- src/docket/sends.py src/docket/reads.py src/docket/store.py src/docket/domain.py src/docket/reminders.py src/docket/mcp_server/server.py` |
| Q5 | no import hidden in a function | `git grep --untracked -n -E '^[[:space:]]+(from\|import) docket' -- src/docket/sends.py src/docket/reads.py src/docket/store.py src/docket/domain.py src/docket/reminders.py src/docket/mcp_server/server.py` |
| Q6 | only the sender, the new module and the store claim, release or mark sent | `git grep --untracked -n -E 'claim_posts\|claim_digest\|release_post\|release_digest\|mark_post_sent\|mark_digest_sent' -- src ':!src/docket/reminders.py' ':!src/docket/sends.py' ':!src/docket/store.py' ':!src/docket/_store_posts.py' ':!src/docket/_store_digests.py'` |
| Q7 | the read side still never touches a key | `git grep --untracked -n -E '\.key\|secret\|token' -- src/docket/reads.py` |
| Q8 | a send writes no request key, audit row or client | `git grep --untracked -n -E 'request_key\|append_audit\|insert_request_key\|AUDIT_ACTIONS\|CLIENTS' -- src/docket/sends.py` |
| Q9 | the expiry is not re-expressed outside the sender, the new module and the store | `git grep --untracked -n -E 'CLAIM_MINUTES\|stale_before' -- src ':!src/docket/reminders.py' ':!src/docket/sends.py' ':!src/docket/store.py' ':!src/docket/_store_posts.py' ':!src/docket/_store_digests.py' ':!src/docket/domain.py'` |
| Q10 | no chat-service text survives | `git grep --untracked -n -E 'Discord\|discord' -- src` |
| Q11 | the new module writes no SQL of its own | `git grep --untracked -n -E 'ALTER TABLE\|CREATE TABLE\|MIGRATION_9\|INSERT INTO\|UPDATE ' -- src/docket/sends.py src/docket/reads.py` |
| Q12 | no new retry key is minted | `git grep --untracked -n -E 'ids\.new_id' -- src/docket/sends.py src/docket/reads.py src/docket/mcp_server/server.py src/docket/domain.py` |

Q7 is the one that keeps 4b's promise honest now that keys exist: `sends.py` reads `post.key` and `digest.key`, `reads.py` may not. Q8 is the one that pins the owner's "no new `request_keys` rows and no new client identity in core": a send is not a task change. Q11 allows the word `UPDATE` nowhere in `sends.py`, because every write goes through a `Store` method.

## 6. Reasonable variations

Not findings on their own:

- the private helper in `sends.py` that finds a send by id, and whether it answers a tuple, a small dataclass or two functions, as long as the order of the checks in AC-8 holds;
- whether `claim_sends` iterates `store.queued_digests()` or any other read that yields every unsent digest, as long as a digest another run holds and a digest with nothing still overdue are both left alone;
- `reads.send_order`'s exact return type, and whether `send_of_post`/`send_of_digest` take `now` positionally or by keyword;
- the field order inside the three new pydantic models, and whether `ClaimedSendResult` is built by `model_dump()` or field by field, as long as its JSON matches the given tests;
- extra tests in `tests/integration/test_claiming_sends_more.py`;
- a progress entry that reports the Start split as a deviation, if `passed + xfailed` is 2263 with 0 failed;
- removing the `CLAIM_MINUTES` re-pin as a plain tuple or as a bare `pytest.param`, and the `1	3` or `1	1` numstat that follows from either.

Findings, however reasonable they look: a second transaction inside `claim_sends`; a claim that answers a send it did not just claim; any field, description or error that carries a key outside `claim_sends`'s answer; an audit row, `request_keys` row, actor or client for a send; a `report_failed` that touches `sent_at`; an `acknowledge` that reads `claimed_at` to decide; a new migration, column, setting or problem code; a change to `reminders.py` beyond AC-1's two lines; and any edit to a given file other than removing its markers.

## 7. Verdict

PASS only when every gate shows what it must, every spot check fails as its row says, the probe ends `FAILURES 0`, every search is silent, and each of AC-1 to AC-14 has a named test or probe line behind it. Write the report to `docs/reviews/phase-04c-claim-and-acknowledge.md` in the form `docs/phase-conventions.md` gives, one `AC-n` row per requirement, then run `.venv/bin/python scripts/check_reports.py --phase 4c`.
