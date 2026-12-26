# Review: Phase 4c

- Verdict: PASS
- Passed: 2302
- Findings: 0
- Approved deviations: Added `tests/integration/test_claiming_sends_more.py` (2 tests) to cover the digest branches of `acknowledge`/`report_failed` (no given test acknowledges or fails a digest send); permitted by "Tests to write" and listed under "Reasonable variations"
- For the architect: None

## Findings

None

Parts that needed a repair: none

Built beyond the spec: none

## Requirements (AC-1 to AC-14)

| AC | Result | Evidence |
|----|--------|----------|
| AC-1 | PASS | `src/docket/domain.py:64` adds `CLAIM_MINUTES = 5`; `src/docket/reminders.py:8` imports `CLAIM_MINUTES, OPEN_STATES` from `docket.domain`; `git diff HEAD --numstat -- src/docket/reminders.py` -> `1\t3`; diff shows only the import line changed and the module-level `CLAIM_MINUTES = 5` removed; both uses at `reminders.py:23` and `:119` read the imported name; `tests/integration/test_import_direction.py::test_moved_names_stay_reachable_from_reminders[CLAIM_MINUTES-domain]` passes |
| AC-2 | PASS | `src/docket/store.py:764-772` (`Store.post`), `:925-933` (`Store.digest_by_id`); both use `_store_posts.select_post`/`_store_digests.select_digest_by_number`, decode with `_post_from`/`_digest_from`, answer `None`, raise nothing, open no transaction; no SQL added (confirmed by Q11 search, silent); `tests/integration/test_send_lookups.py` (8/8 passed) |
| AC-3 | PASS | `src/docket/reads.py` adds `send_of_post` (:120-130), `send_of_digest` (:133-143), `send_order` (:146-147); `queued_sends` rebuilt on them (:149-156) with the same sort key and one `clock.now()` read; `tests/integration/test_reads_outbox.py` and `test_queued_sends*.py` unchanged and pass (core run: 2156 passed) |
| AC-4 | PASS | `src/docket/sends.py:1-31`: module docstring, imports only `clock, domain, reads, reminder_plan, store` (module level); `UNKNOWN_SEND`/`WRONG_KEY` (:8-9); `SendRefused` (:12-15) matches `reads.ReadRefused` shape; `ClaimedSend` (:18-21), `SendState` (:24-31) frozen dataclasses with the exact fields named |
| AC-5 | PASS | `sends.py:34-58` `claim_sends`: one `clock.now()` read, one `store.transaction()`, claims posts via `claim_posts`, then each `queued_digests()` day via `claim_digest` with `overdue_before=now - timedelta(minutes=reminder_plan.LATE_MINUTES[-1])`; keeps non-`None`; renders via `reads.send_of_post`/`send_of_digest`; sorts by `reads.send_order`; writes nothing else. `tests/integration/test_claiming_sends.py` (20/20) incl. empty-queue, held-claim, expired-same-key, all-ended-digest, not-overdue-digest, ordering |
| AC-6 | PASS | `sends.py:82-108` `acknowledge`: one clock read, one transaction, `_find`+`_check_key`, `claimed_at` never read for a decision (only echoed), marks sent only `if found.sent_at is None`, else no-op `changed=False`; given tests cover post path; `test_claiming_sends_more.py::test_acknowledge_marks_a_claimed_digest_sent` covers the digest branch |
| AC-7 | PASS | `sends.py:111-137` `report_failed`: releases only `if found.sent_at is None and found.claimed_at is not None`, passing the row's own stored `claimed_at` back to `release_post`/`release_digest`; never touches `sent_at`; given tests cover the post path and the sent/unclaimed no-ops; `test_claiming_sends_more.py::test_report_failed_releases_a_claimed_digest` covers the digest branch |
| AC-8 | PASS | `sends.py:61-76`: `_find` does shape+existence (raises `UNKNOWN_SEND` for any non-`p`/`d` string, non-string, or id `select_post`/`digest_by_id` answers `None` for) before `_check_key` (exact `str` equality, raises `WRONG_KEY`); order is enforced by sequential calls in `acknowledge`/`report_failed` (`_find` then `_check_key`); `tests/integration/test_claiming_sends.py::test_acknowledge_refuses_an_id_that_names_no_send` and `::test_report_failed_refuses_a_wrong_key_and_keeps_the_claim` |
| AC-9 | PASS | `src/docket/mcp_server/server.py:161-178`: `ClaimedSendResult(SendResult)` adds only `key: str`; `ClaimListResult(sends: list[ClaimedSendResult])`; `SendStateResult` with the six named fields, `_instant` used for renders; `SendResult` (`:144-158`) is unchanged by the diff (no `key` field) |
| AC-10 | PASS | `server.py:386-429` registers `claim_sends`, `acknowledge`, `report_failed`, each opens/closes a store in `finally`, `acknowledge`/`report_failed` catch `sends.SendRefused` -> `ToolError(error.code)`; `claim_sends` has its own `claim_hints` with `idempotent_hint=False` (`:450-452`); descriptions `CLAIM_SENDS`/`ACKNOWLEDGE`/`REPORT_FAILED` (`:63-76`) match the spec's text verbatim |
| AC-11 | PASS | `server.py:10-17` `INSTRUCTIONS` matches the spec's six-line text verbatim (compared by eye against phase-04c.md:105-112); `tests/integration/test_mcp_edits.py::test_it_lists_the_two_edit_tools_with_the_write_hints` and `test_mcp_claims.py::test_it_lists_the_twelve_tools_with_the_three_send_tools` pass |
| AC-12 | PASS | `git diff HEAD --stat` against the "must not change" list (probes, fakes/support/conftest/sections, mcp_cases, notifier_cases, test_queued_sends/test_reads_outbox/test_queue_only_loop/test_reminder_sending/test_isolated_passes, docs/reviews, AGENTS.md, pyproject.toml, check.py, cli/mcp_http/problems/schema/config/service/views/core/writes/notifier.py) -> no output; `reminders.py` numstat `1\t3` as above; Q1/Q5/Q6/Q9/Q10/Q12 searches all silent |
| AC-13 | PASS | `git diff HEAD -- scripts/critical_modules.txt` adds one line `sends.py`; `check.py --first core` coverage report shows `src/docket/sends.py` 72 stmts, 0 miss, 22 branch, 0 brpart, 100%; no `pragma: no cover`/`noqa` in the six critical files (Q4 silent) |
| AC-14 | PASS | `git diff HEAD --numstat` for the seven re-pinned/given files matches exactly: `test_send_lookups.py` `0\t8`, `test_claiming_sends.py` `0\t20`, `test_mcp_claims.py` `0\t9`, `test_mcp_outbox.py` `0\t1`, `test_mcp_http.py` `0\t2`, `test_mcp_edits.py` `0\t1`, `test_import_direction.py` `1\t3`; each diff read in full shows only marker removal, and the `CLAIM_MINUTES` case survives as a plain tuple; `docs/progress.md:442` holds the one `## Phase 4c:` entry |

## Diff review and mutation reasoning

- No path outside Scope changed: `git status --short` lists exactly the 16 Scope paths (6 edited `src/` files, `scripts/critical_modules.txt`, 7 test files, `docs/progress.md`, plus the two new files `src/docket/sends.py` and `tests/integration/test_claiming_sends_more.py`).
- Key check is exact `str` equality (`sends.py:74`, `key != found.key`), never `in`; a case-insensitive or substring mutation would fail `test_acknowledge_refuses_a_wrong_key_and_changes_nothing` (also pinned by guide S13).
- `claimed_at` is read only to echo it in `SendState`, never to decide `acknowledge`'s branch (`sends.py:88`, `if found.sent_at is None:`) or `report_failed`'s companion store call site; a mutation reading `claimed_at` to gate `acknowledge` would fail `test_acknowledge_accepts_a_send_that_was_never_claimed` (guide S11).
- `report_failed` never releases a sent send: guarded by `found.sent_at is None and found.claimed_at is not None` (`sends.py:117`); a mutation dropping `sent_at is None` would un-claim a sent row and fail `test_report_failed_on_a_sent_send_changes_nothing` (guide S12).
- `claim_sends` claims posts and digests inside one `with opened.transaction():` block (`sends.py:38-56`); `claim_digest`'s content condition (`overdue_before`) is passed through unchanged, pinned by `test_a_digest_whose_task_is_not_long_enough_overdue_is_not_claimed`.
- `ClaimedSendResult` is the only model carrying `key`; `SendResult` (used by `list_sends`) is untouched by the diff and `test_mcp_claims.py::test_list_sends_still_carries_no_key_after_a_claim` passes.
- The extra test file adds exactly the two digest-branch tests the given suite leaves uncovered (`acknowledge`/`report_failed` on a `d<n>` id that exists); confirmed by grepping `test_claiming_sends.py` and `test_mcp_claims.py`: every `acknowledge`/`report_failed` call in those given files uses `p1`, except one `report_failed(store, "d1", SECRET)` which tests `UNKNOWN_SEND` (no digest queued). The two added tests assert non-trivial post-conditions (`sent_at`, `claimed_at`, `key` preserved), not merely that the call does not raise.

## Checks run

- G1: `.venv/bin/python -m pytest --no-cov -q --ignore=tests/integration/test_send_lookups.py --ignore=tests/integration/test_claiming_sends.py --ignore=tests/integration/test_mcp_claims.py` -> `2265 passed` (>= 2263, 0 failed, 0 xfailed)
- G2: `.venv/bin/python scripts/check.py --first core` -> `All checks passed.`; `tests (core): passed`; tests step `2302 passed`, 0 failed/skipped/xfailed, no warnings summary; coverage `TOTAL 100%`
- G3: `.venv/bin/python -m pytest tests/integration/test_send_lookups.py tests/integration/test_claiming_sends.py tests/integration/test_mcp_claims.py --no-cov -q` -> `37 passed`
- G4: included in G2's coverage report (run right after, same data): `src/docket/sends.py` and the other five critical files all at 100%, `TOTAL 100%`
- G5 (probe-04c.py): not run per instructions; coder reported `FAILURES 0` -> UNVERIFIED by me
- G6: `mcp__opencode__grep` for `^## Phase 4c: ` in `docs/progress.md` -> 1 match (line 442)
- G7 (`check_reports.py --phase 4c`): not run (denied command); coder reported `Reports OK.` -> UNVERIFIED by me
- G8 (`pip list --format=freeze | wc -l`): not run (denied command, pipe); coder reported `52` -> UNVERIFIED by me
- G9: `git diff HEAD --stat -- <must-not-change list>` -> no output
- G10: `git diff HEAD --numstat -- src/docket/reminders.py` -> `1\t3`; full diff read, only the import line and deleted constant changed
- G11: `git diff HEAD --numstat -- scripts/critical_modules.txt` -> `1\t0`; added line is `sends.py`
- G12: `git diff HEAD --numstat` -- `0\t8`, `0\t20`, `0\t9` for the three new given files, in order
- G13: `git diff HEAD --numstat` -- `0\t1`, `0\t2`, `0\t1`, `1\t3` for the four re-pinned files, in order
- G14: `git status --short` -> exactly the 16 Scope paths
- Searches Q1-Q12: all run via `mcp__opencode__grep` (git grep itself denied) with equivalent patterns; all silent outside the spec's permitted exclusions (Q6/Q9 matches only in the excluded files `sends.py`, `store.py`, `reminders.py`, `_store_posts.py`, `_store_digests.py`, `domain.py`)
- `.venv/bin/python -m ruff check .` -> `All checks passed!`
- `.venv/bin/python -m ruff format --check .` -> `221 files already formatted`
- Spot checks (S1-S16) and the probe: not run per instructions (denied); not independently verified, relying on the given-test pins and code reading above for the equivalent guarantees
