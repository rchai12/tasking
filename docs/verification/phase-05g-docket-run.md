# Verification guide: Phase 5g (docket run)

Spec: `docs/phases/phase-05g-docket-run.md`. Follow `docs/phase-conventions.md` ("For the verifier"). Never connect to Google, Microsoft Graph, the shared Discord service, Discord, the email service or Conductor, never read the Keychain, and never open the real data folder.

## 1. Coder ran

Stop with FAIL ("the coder did not run") if any of these is missing:


- `grep -c "^## Phase 5g: " docs/progress.md` prints `1`

Stop with FAIL ("the coder stopped") if that entry's first `Follow-ups` line starts with `Stopped:`, as "A stopped coder" in `docs/phase-conventions.md` says. With no entry, `git status --short` tells "the coder did not run" (no Scope path changed) from "the coder broke off without reporting" (Scope paths changed; name them under `For the architect`).

Stop with FAIL ("the baseline is not committed") if `git ls-files --error-unmatch docs/phases/phase-05g-docket-run.md tests/unit/test_settings_digest_time.py tests/integration/test_service.py tests/e2e/test_cli_run.py docs/verification/probe-05g.py` fails: the diff gates can only be judged against a committed spec and given files. If the coder's work is already committed (a commit after the spec's, and a clean tree), judge every `git diff HEAD` gate against the spec's commit instead (`git log --diff-filter=A --format=%h -1 -- docs/phases/phase-05g-docket-run.md`), and the `git status --short` gate with `git diff <that commit> --name-status`.

## 2. Gates

Run each from the repository root, in this order: `.venv/bin/python scripts/accept.py --phase 5g --guide` runs them and the searches, one line each. Given test count: 34.

| # | Command | Must show |
|---|---|---|
| G1 | `.venv/bin/python -m pytest --no-cov -q --ignore=tests/integration/test_service.py --ignore=tests/e2e/test_cli_run.py --ignore=tests/unit/test_settings_digest_time.py` | at least 1995 passed, 0 failed (the coder's `*_more.py` tests add to the count) |
| G2 | `.venv/bin/python scripts/check.py --first core` | last line `All checks passed.`; summary lists `tests (core): passed`; at least 2029 passed, 0 failed, 0 skipped |
| G3 | `.venv/bin/python -m pytest tests/unit/test_settings_digest_time.py tests/integration/test_service.py tests/e2e/test_cli_run.py --no-cov -q` | `34 passed` |
| G4 | `.venv/bin/python -m coverage report --include=src/docket/service.py,src/docket/config.py,src/docket/cli.py --fail-under=100`, right after `check.py` | exit 0, `TOTAL` at `100%` |
| G5 | `.venv/bin/python docs/verification/probe-05g.py` | last line `FAILURES 0` |
| G6 | `grep -c "^## Phase 5g: " docs/progress.md` | `1` |
| G7 | `.venv/bin/python scripts/check_reports.py --phase 5g` | `Reports OK.` |
| G8 | `git diff HEAD --stat -- docs/verification/probe-05g.py tests/notifier_cases.py tests/fakes.py tests/support.py tests/conftest.py tests/sections.toml docs/reviews AGENTS.md pyproject.toml scripts/check.py scripts/tooling_modules.txt src/docket/server.py src/docket/reminders.py src/docket/store.py src/docket/schema.py src/docket/parsing.py` | no output |
| G9 | `git diff HEAD --numstat -- tests/unit/test_settings_digest_time.py tests/integration/test_service.py tests/e2e/test_cli_run.py` | `0	3	tests/unit/test_settings_digest_time.py`, `0	7	tests/integration/test_service.py` and `0	3	tests/e2e/test_cli_run.py` (the markers, nothing else) |
| G10 | `git status --short` | only the Scope paths |
| G11 | `.venv/bin/python -m pip list --format=freeze \| wc -l` | `52` (no package is added) |

## 3. Spot checks

For a module under `src/`, write the change as an exact old and new text in the module the coder wrote and run `.venv/bin/python scripts/spot_check.py <module> --old '<old>' --new '<new>' --test '<deciding test>' --row S<n>`; it restores the module and prints one line. For any other file:
1. Copy the module outside the repository.
2. Make the change described in the module the coder wrote.
3. Run the deciding test with `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m pytest '<test>' --no-cov -q --tb=line`, and confirm it fails with the "Broken" value; rerun with `-vv` only when it doesn't.
4. Restore the module from your copy, delete `src/docket/__pycache__`, and confirm `git diff` is as before.

A different failure from the "Broken" column is a note, not a finding; a pass is a finding.

| # | Module | Change | Deciding test | Correct | Broken |
|---|---|---|---|---|---|
| S1 | `service.py`, the stop handlers | install no handler (read the current ones instead) | `tests/integration/test_service.py::test_a_stop_signal_ends_the_loop_and_the_handlers_are_restored[sigterm]` | the loop ends on the signal | `assert (False)` (the test's guard refuses to raise the signal) |
| S2 | `service.py`, the way out | never restore the earlier handlers | `tests/integration/test_service.py::test_an_api_that_fails_still_stops_the_loop` | the earlier handlers back | `assert {<Signals.SIG... 0x...>} == {<Signals.SIG..._int_handler>}` |
| S3 | `service.py`, the loop thread | catch only `KeyError` around the loop | `tests/integration/test_service.py::test_a_loop_that_cannot_start_leaves_the_api_serving_and_says_nothing` | nothing reaches `threading.excepthook` | `assert ([True], [<cl...StoreError'>]) == ([True], [])` |
| S4 | `service.py`, the loop thread | pass the digest time with its hour set to 7 | `tests/integration/test_service.py::test_with_a_notifier_the_loop_runs_beside_the_api[slot-ahead]` | `digest=False` | `assert LoopStatus(pa...0, skipped=()) == LoopStatus(pa...0, skipped=())` |
| S5 | `service.py`, the checks | say a line before checking the zone | `tests/integration/test_service.py::test_a_service_that_cannot_start_serves_nothing[no-zone]` | nothing said | `assert ([], ['early'], False) == ([], [], False)` |
| S6 | `config.py`, `_FIELD_MESSAGES` | leave out the digest time's entry | `tests/unit/test_settings_digest_time.py::test_a_bad_digest_time_is_refused_with_a_constant_message[hour-24]` | `DOCKET_DIGEST_TIME must be HH:MM` | `assert 'Invalid docket settings.' == 'DOCKET_DIGES...must be HH:MM'` |
| S7 | `config.py`, the digest time | hand the text to pydantic instead of `parsing.parse_time` | `tests/unit/test_settings_digest_time.py::test_a_bad_digest_time_is_refused_with_a_constant_message[seconds]` | `ConfigError` | `Failed: DID NOT RAISE ConfigError` |
| S8 | `cli.py`, `run` | drop `ConfigError` from the caught errors | `tests/e2e/test_cli_run.py::test_run_refuses_to_start[no-zone]` | exit 1 with the message | `assert (1, '', '') == (1, '', 'DOCK...is not set\n')` |
| S9 | `service.py`, serving | start the loop thread even with no notifier | `tests/integration/test_service.py::test_without_a_notifier_only_the_api_runs` | `[(8767, False)]` | `assert [(8767, True)] == [(8767, False)]` |

## 4. Probe

Run `.venv/bin/python docs/verification/probe-05g.py` from the repository root. It is a given file: do not edit it. Every line must end in `ok`; the last line must be `FAILURES 0`. A stop at the probe's own `assert` lines, before its self-check prints `ok`, is the probe's fault: report it under "For the architect", not as a finding. It touches no network, Keychain or real data folder.

The probe starts `docket run` as real child processes with real uvicorn on 127.0.0.1 and an in-memory keychain. With the fake-style notifier it waits for a recorded loop pass, posts one intake request twice (201 then 200, one task), sends SIGTERM, and requires exit 0, an empty stderr and `run_service` returning; a restart on the same data folder must deliver no notice or digest key twice. Through the real CLI with no notifier it requires the two lines, intake served, a clean SIGINT stop and no loop pass. The given tests replace the server and never send a real signal to a process.

## 5. Searches

Each prints nothing. A match is a finding against the rule it names.

| # | Rule | Command |
|---|---|---|
| Q1 | no network code | `git grep --untracked -n -E 'import (socket\|ssl\|http\|urllib\|requests\|httpx)([^A-Za-z_]\|$)\|from (socket\|ssl\|http\|urllib\|requests\|httpx)([^A-Za-z_]\|$)' -- src` |
| Q2 | no output outside the CLI | `git grep --untracked -n -E 'print\(\|logging\|logger\|warnings\.warn' -- src ':!src/docket/cli.py'` |
| Q3 | time read only in clock.py, through the module | `git grep --untracked -n -E 'datetime\.now\|datetime\.utcnow\|date\.today\|time\.time\(\|from docket\.(clock\|ids) import' -- src ':!src/docket/clock.py'` |
| Q4 | no coverage or lint exclusions in this phase's modules | `git grep --untracked -n -E 'pragma: no cover\|noqa' -- src/docket/service.py src/docket/config.py src/docket/cli.py` |
| Q5 | only the service installs signal handlers or starts threads | `git grep --untracked -n -E 'signal\.signal\(\|threading\.Thread\(' -- src ':!src/docket/service.py'` |
| Q6 | no daemon thread, no thread hook and no join timeout in the service | `git grep --untracked -n -E 'daemon\|excepthook\|\.join\([^)]' -- src/docket/service.py` |
| Q7 | the service calls the server, store, loop and zone check through their modules, so tests replace them in one place | `git grep --untracked -n -E 'from docket\.(server\|store\|reminders\|config) import (build_app\|run_app\|open_store\|run_loop\|home_zone)' -- src/docket/service.py` |

(In the table, `\|` is a `|` in the command.)

## 6. Reasonable variations

These are correct even though the spec does not spell them out:

- Installing the handlers with a nested function, a small class or `functools.partial`, as long as each only sets the stop event.
- Running the loop through a private function in `service.py` passed as the thread's target.
- Wrapping the server call in `try`/`finally` in any shape, as long as the stop is set, the thread joined and the handlers restored on every way out.
- Private helpers inside the Scope modules, and extra behaviour tests in `*_more.py` files.

## 7. Verdict

Write `docs/reviews/phase-05g-docket-run.md` in the form `docs/phase-conventions.md` gives (`# Review: Phase 5g`), then run `.venv/bin/python scripts/check_reports.py --phase 5g`; it must print `Reports OK.`
