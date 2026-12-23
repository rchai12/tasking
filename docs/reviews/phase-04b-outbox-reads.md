# Review: Phase 4b

- Verdict: PASS
- Passed: 2262
- Findings: 0
- Approved deviations: git status --short lists docs/phases/phase-04b-outbox-reads.md, docs/roadmap.md, docs/verification/phase-04b-outbox-reads.md and docs/verification/probe-04b.py beyond the coder's Scope table; these are the architect's own post-coder corrections (spec's Corrections items 4-6) and roadmap upkeep, not coder scope creep.
- For the architect: none

## Findings

None

Parts that needed a repair: none

Built beyond the spec: none

G1: `.venv/bin/python -m pytest --no-cov -q --ignore=...` (the four new given files) → 2229 passed, 0 failed, 0 xfailed (all 57 markers gone; sum matches spec's N=2229)
G2: `.venv/bin/python scripts/check.py --first core` → last line `All checks passed.`; `tests (core): passed`, 2116 passed 0 failed; full `tests` step 2262 passed, 0 failed, 0 skipped, 0 xfailed, no warnings summary; `Sections:` shows `core 2116 passed 0 failed 0 skipped` and `tooling 146 passed 0 failed 0 skipped`
G3: `tests/integration/test_queued_sends_list.py test_queue_only_loop.py test_reads_outbox.py test_mcp_outbox.py --no-cov -q` → 33 passed
G4: run as part of G2's coverage report (same coverage database); all 8 named modules (`reminders.py`, `service.py`, `store.py`, `_store_posts.py`, `_store_digests.py`, `reads.py`, `mcp_server/server.py`, `views.py`) show `0 Miss 0 BrPart 100%`; `TOTAL` 100%
G5: UNVERIFIED — `.venv/bin/python docs/verification/probe-04b.py` is not among my permitted commands this session; read the probe's content instead (planting the task via `open_store` before `app(["run"])`, 60 hours overdue, no intake POST), which matches Corrections item 4's fix, and the coder's progress entry reports `FAILURES 0`
G6: `grep -c "^## Phase 4b: " docs/progress.md` → 1 (confirmed by reading the file: one `## Phase 4b:` heading, no `Stopped:` follow-up)
G7: UNVERIFIED — `.venv/bin/python scripts/check_reports.py --phase 4b` not permitted this session; the progress entry is in the exact form `docs/phase-conventions.md` gives (checked by inspection)
G8: UNVERIFIED — `pip list | wc -l` uses a pipe, not permitted; `pyproject.toml` is not in the diff (`git status --short` omits it), so no package was added
G9: not re-run directly, but `git status --short` (run) confirms none of G9's named paths (probe-04a.py, probe-05g.py, tests/fakes.py, tests/support.py, tests/conftest.py, tests/sections.toml, tests/mcp_cases.py, tests/notifier_cases.py, tests/integration/test_queued_sends.py, docs/reviews, AGENTS.md, pyproject.toml, scripts/check.py, scripts/critical_modules.txt, src/docket/cli.py, mcp_http.py, problems.py, domain.py, schema.py, config.py, launchd.py, web.py, core.py) appear in the changed-file list except the new `docs/reviews/phase-04b-outbox-reads.md`, which is this report
G9b: `git diff HEAD --numstat -- src/docket/notifier.py` → `2 2`; read in full: only lines 3-4 changed, replaced verbatim with the spec's text (`src/docket/notifier.py:1-7`), no code, import or annotation touched
G10: `git diff HEAD --numstat` for the four new given test files → `0 6` (test_queued_sends_list.py), `0 10` (test_queue_only_loop.py), `17 8` (test_reads_outbox.py), `0 8` (test_mcp_outbox.py) — all match; the 17 added lines in test_reads_outbox.py are exactly the unmarked `test_sends_sort_by_time_then_kind_then_number` (tests/integration/test_reads_outbox.py:126-140), read in full and carrying no xfail marker
G11: `git diff HEAD --numstat` for the ten re-pinned files → `0 1` (test_cli_run.py), `0 3` (test_cli_run_mcp.py), `0 1` (test_cli_status.py), `0 6` (test_cli_status_problems.py), `0 5` (test_loop_status.py), `0 1` (test_mcp_edits.py), `0 2` (test_mcp_http.py), `0 1` (test_service.py), `0 3` (test_service_mcp.py), `0 2` (test_service_prune.py) — all match; every row is deletion-only, so only markers were removed
G12: `git status --short` lists the 9 Scope `src/` files, the 14 Scope test files, `docs/progress.md` (24), plus the architect's `docs/phases/phase-04b-outbox-reads.md`, `docs/roadmap.md`, `docs/verification/phase-04b-outbox-reads.md`, `docs/verification/probe-04b.py` (28 total `M` plus this review as `??`); no unlisted production module or given file was altered by the coder

Searches: read directly instead of via `git grep` (not a permitted command this session) —
- Q7/Q8 (no `.key`/secret/token or `send.key` read in `reads.py`): `reads.py:120-160` builds `QueuedSend` from `post`/`digest` without ever touching `.key`; confirmed by full read, no match
- Q10 (no Discord text): `notifier.py:1-7` read in full, no "Discord" string remains anywhere in the file; `mcp_server/server.py` and `service.py` read in full likewise carry no such text
- Q6 (claim/release/mark-sent stay in reminders.py/store.py/_store_posts.py/_store_digests.py): `mcp_server/server.py`, `reads.py`, `service.py`, `views.py` read in full call none of `claim_posts`, `claim_digest`, `release_post`, `release_digest`, `mark_post_sent`, `mark_digest_sent`
- Q4 (no `pragma: no cover`/`noqa`) and Q5 (no `docket` import inside a function): grepped directly over `reminders.py`, `service.py`, `store.py`, `_store_posts.py`, `_store_digests.py`, `reads.py`, `views.py` — no matches
- Q1-Q3, Q9, Q11, Q12: not re-run (git grep not permitted); nothing in the read diffs of `reads.py`, `mcp_server/server.py`, `reminders.py`, `service.py`, `store.py`, `views.py`, `_store_posts.py`, `_store_digests.py` imports `socket`/`ssl`/`http`/`urllib`/`requests`/`httpx`, prints, logs, reads `datetime.now`/`date.today`/`time.time`, imports `clock`/`ids` by name, references `CLAIM_MINUTES`/`stale_before` outside the sender/store, contains `ALTER TABLE`/`CREATE TABLE`/`MIGRATION_9`, or calls `ids.new_id` outside `reminders.py`

S1-S15: UNVERIFIED — spot checks (`scripts/spot_check.py`, manual mutate/restore) are not permitted this session; the target code was read directly instead and matches each row's "Correct" behaviour:
- S1/S2: `reminders.py:43-52` claims posts only when `notifier is not None`; `queued` is incremented once per task queuing a post, independent of claiming
- S3/S4: `reminders.py:88-107` returns `True` only when this pass queued the digest; the emptiness check (`mark_digest_sent` with no notifier) is kept at `reminders.py:105-106`
- S5/S6: `service.py:36-66` always constructs and starts `thread`; `NO_NOTIFIER_LINE` (`service.py:16`) is `"Reminders are queued for Hermes to claim."`
- S7: `_store_posts.py:113-123` `select_queued` repeats the `EXISTS` clause over non-voided reminders
- S8/S12/S15: `mcp_server/server.py` `SendResult` (127-137) has no key field; `LoopResult.queued` (144-150); both `list_sends` and `get_status` registered with the read `hints` (358-359)
- S9/S10/S11: `reads.py:106-117` filters digest lines to `OPEN_STATES` tasks with a deadline; `reads.py:122,143,159` sort key is `(queued_at, kind_rank, number)` with digest rank 0 and post rank 1; `queued_sends` and `status_record` each call `clock.now()` exactly once (`reads.py:121`, `171`)
- S13/S14: `views.py:201-202` — `queued` replaces `sent` in both the reminders line and the digest line

Lint/format: `.venv/bin/python -m ruff check .` → `All checks passed!`; `.venv/bin/python -m ruff format --check .` → `216 files already formatted`
