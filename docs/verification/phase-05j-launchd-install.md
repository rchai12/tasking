# Verification guide: Phase 5j (the launchd install)

Spec: `docs/phases/phase-05j-launchd-install.md`. Follow `docs/phase-conventions.md` ("For the verifier"). Never connect to Google, Microsoft Graph, the shared Discord service, Discord, the email service or Conductor, never read the Keychain, and never open the owner's data folder.

**This phase has one rule above the others:** nothing you run may reach the real launchd. Do not run `launchctl` yourself, do not open, read or write anything under `~/Library/LaunchAgents`, and do not run `docket install` or `docket uninstall` from your own shell. Every gate, spot check and probe line below works against a throwaway directory with `launchctl` replaced. If a gate or the probe appears to have loaded a real agent, stop and report it as a finding before anything else.

## 1. Coder ran

Stop with FAIL ("the coder did not run") if this is missing:

- `grep -c "^## Phase 5j: " docs/progress.md` prints `1`

Stop with FAIL ("the coder stopped") if that entry's first `Follow-ups` line starts with `Stopped:`, as "A stopped coder" in `docs/phase-conventions.md` says. With no entry, `git status --short` tells "the coder did not run" (no Scope path changed) from "the coder broke off without reporting" (Scope paths changed; name them under `For the architect`).

Stop with FAIL ("the baseline is not committed") if `git ls-files --error-unmatch docs/phases/phase-05j-launchd-install.md tests/unit/test_launchd_plan.py tests/integration/test_launchd_install.py tests/e2e/test_cli_install.py docs/verification/probe-05j.py` fails: the diff gates can only be judged against a committed spec and given files. If the coder's work is already committed (a commit after the spec's, and a clean tree), judge every `git diff HEAD` gate against the spec's commit instead (`git log --diff-filter=A --format=%h -1 -- docs/phases/phase-05j-launchd-install.md`), and the `git status --short` gate with `git diff <that commit> --name-status`.

## 2. Gates

Run each from the repository root, in this order: `.venv/bin/python scripts/accept.py --phase 5j --guide` runs them and the searches, one line each. Given test count: 34 functions in 41 cases. Every count is a floor: the architect had no shell, and 2131 is the verified total after Phase 5i.

| # | Command | Must show |
|---|---|---|
| G1 | `.venv/bin/python -m pytest --no-cov -q --ignore=tests/unit/test_launchd_plan.py --ignore=tests/integration/test_launchd_install.py --ignore=tests/e2e/test_cli_install.py` | at least 2131 passed, 0 failed, 0 xfailed (the coder's `*_more.py` tests add to the count) |
| G2 | `.venv/bin/python scripts/check.py --first core` | last line `All checks passed.`; summary lists `tests (core): passed`; at least 2172 passed, 0 failed, 0 skipped, 0 xfailed; every line of the `Sections:` table shows 0 failed |
| G3 | `.venv/bin/python -m pytest tests/unit/test_launchd_plan.py tests/integration/test_launchd_install.py tests/e2e/test_cli_install.py --no-cov -q` | at least `41 passed`, 0 failed |
| G4 | `.venv/bin/python -m coverage report --include=src/docket/launchd.py,src/docket/cli.py --fail-under=100`, right after `check.py` | exit 0, `TOTAL` at `100%` |
| G5 | `.venv/bin/python docs/verification/probe-05j.py` | every line ends in `ok`; last line `FAILURES 0` |
| G6 | `grep -c "^## Phase 5j: " docs/progress.md` | `1` |
| G7 | `.venv/bin/python scripts/check_reports.py --phase 5j` | `Reports OK.` |
| G8 | `git diff HEAD --stat -- docs/verification/probe-05j.py tests/notifier_cases.py tests/loop_cases.py tests/fakes.py tests/support.py tests/conftest.py tests/sections.toml docs/reviews AGENTS.md pyproject.toml scripts/check.py scripts/tooling_modules.txt src/docket/config.py src/docket/service.py src/docket/server.py src/docket/store.py src/docket/schema.py src/docket/reminders.py src/docket/pruning.py src/docket/problems.py src/docket/core.py src/docket/domain.py src/docket/web.py` | no output |
| G9 | `git grep -n "reason=MARK" -- tests` | no output: all 34 markers are gone (the `MARK` constants stay, so do not grep for the reason text) |
| G10 | `git diff HEAD --numstat -- tests/unit/test_launchd_plan.py tests/integration/test_launchd_install.py tests/e2e/test_cli_install.py` | `0	11`, `0	13` and `0	10` for those paths, in that order: pure deletions |
| G11 | `git status --short` | only the Scope paths of the spec |

## 3. Spot checks

For a module under `src/`, write the change as an exact old and new text in the module the coder wrote and run `.venv/bin/python scripts/spot_check.py <module> --old '<old>' --new '<new>' --test '<deciding test>' --row S<n>`; it restores the module and prints one line. For any other file:
1. Copy the module outside the repository.
2. Make the change described in the module the coder wrote.
3. Run the deciding test with `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m pytest '<test>' --no-cov -q --tb=line`, and confirm it fails with the "Broken" value; rerun with `-vv` only when it doesn't.
4. Restore the module from your copy, delete `src/docket/__pycache__`, and confirm `git diff` is as before.

A different failure from the "Broken" column is a note, not a finding; a pass is a finding. No spot check may let a real `launchctl` run: every deciding test below replaces `launchd.run_launchctl`, so check that your change has not removed that seam.

| # | Module | Change | Deciding test | Correct | Broken |
|---|---|---|---|---|---|
| S1 | `launchd.py`, `install`'s check order | read `clients.client_tokens()` before `config.home_zone` | `tests/integration/test_launchd_install.py::test_a_missing_zone_is_refused_before_anything_is_written` | `ConfigError: DOCKET_TIME_ZONE is not set` | a `keyring.errors.NoKeyringError` from the guard keychain instead of `ConfigError` |
| S2 | `launchd.py`, `plan` | `"KeepAlive": False` | `tests/integration/test_launchd_install.py::test_an_install_writes_the_plist_and_loads_it` | the agent is restarted after any exit | `assert (True, False, 10) == (True, True, 10)` |
| S3 | `launchd.py`, `plan` | `ThrottleInterval` 0 | `tests/integration/test_launchd_install.py::test_an_install_writes_the_plist_and_loads_it` | `10` | `assert (True, True, 0) == (True, True, 10)` |
| S4 | `launchd.py`, `plan` | write the digest time with `.isoformat()` | `tests/unit/test_launchd_plan.py::test_the_plan_holds_the_program_the_settings_and_nothing_else` | `'DOCKET_DIGEST_TIME': '07:00'` | a dict diff showing `'07:00:00'` where `'07:00'` is expected |
| S5 | `launchd.py`, the log files | create them without setting the mode (leave `0o644`) | `tests/integration/test_launchd_install.py::test_the_plist_the_logs_and_the_data_folder_are_private` | `(384, 384)` | `assert (420, 420) == (384, 384)` |
| S6 | `launchd.py`, `install` | bootstrap first, then boot out | `tests/integration/test_launchd_install.py::test_an_install_writes_the_plist_and_loads_it` | `bootout` then `bootstrap` | the two recorded calls in the other order |
| S7 | `launchd.py`, `install` | ignore `bootstrap`'s return code | `tests/integration/test_launchd_install.py::test_a_bootstrap_that_fails_is_reported_and_the_plist_stays` | `LaunchdError` | `Failed: DID NOT RAISE <class 'docket.launchd.LaunchdError'>` |
| S8 | `launchd.py`, `install` | raise when `bootout`'s code is not 0 | `tests/integration/test_launchd_install.py::test_a_bootout_that_finds_nothing_loaded_is_not_a_failure` | the install succeeds | `docket.launchd.LaunchdError: launchctl could not load local.docket.` |
| S9 | `launchd.py`, `uninstall` | return `True` whatever was there | `tests/e2e/test_cli_install.py::test_uninstall_without_an_install_is_quiet` | `local.docket was not installed.` | `assert (0, 'Removed local.docket: ...\n', '') == (0, 'local.docket was not installed.\n', '')` |
| S10 | `views.py`, `install_lines` | leave out the token note | `tests/unit/test_launchd_plan.py::test_the_install_lines_name_the_plist_the_logs_and_the_token_rule` | four lines | a list of three lines against the expected four |
| S11 | `launchd.py`, `run_launchctl` | let `subprocess.TimeoutExpired` propagate | `tests/unit/test_launchd_plan.py::test_a_launchctl_that_hangs_is_a_code_not_a_traceback` | `124` | `subprocess.TimeoutExpired: Command ... timed out after 1 seconds` |

## 4. Probe

Run `.venv/bin/python docs/verification/probe-05j.py` from the repository root. It is a given file: do not edit it. Every line must end in `ok`; the last line must be `FAILURES 0`. A stop at the probe's own `assert` lines, before its self-check prints `ok`, is the probe's fault: report it under "For the architect", not as a finding.

The probe runs the real `docket install` and `docket uninstall` in real child processes, each with its own temporary `HOME` and data folder, and in each child it replaces `launchd.run_launchctl` with a recorder and `clients.get_secret` with a synthetic token, so **no real `launchctl` runs, no real `~/Library/LaunchAgents` is touched and the Keychain is never read**. It then reads the written plist from its own temporary folder with `plistlib` and, when `/usr/bin/plutil` exists, validates it with `plutil -lint`, which only parses a file and speaks to no service. One check replaces `launchd`'s own `subprocess` instead, so the exact command line `/bin/launchctl bootout gui/<uid>/local.docket` is pinned without any process being started; that check reports a module that binds `run` directly rather than running the tool. It checks the four lines, both refusals, the file modes, idempotency and a quiet second uninstall.

## 5. Searches

Each prints nothing. A match is a finding against the rule it names.

| # | Rule | Command |
|---|---|---|
| Q1 | no network code | `git grep --untracked -n -E 'import (socket\|ssl\|http\|urllib\|requests\|httpx)([^A-Za-z_]\|$)\|from (socket\|ssl\|http\|urllib\|requests\|httpx)([^A-Za-z_]\|$)' -- src` |
| Q2 | no output outside the CLI | `git grep --untracked -n -E 'print\(\|logging\|logger\|warnings\.warn' -- src ':!src/docket/cli.py'` |
| Q3 | time read only in clock.py, through the module | `git grep --untracked -n -E 'datetime\.now\|datetime\.utcnow\|date\.today\|time\.time\(\|from docket\.(clock\|ids) import' -- src ':!src/docket/clock.py'` |
| Q4 | no coverage or lint exclusions in this phase's modules | `git grep --untracked -n -E 'pragma: no cover\|noqa' -- src/docket/launchd.py src/docket/views.py src/docket/cli.py` |
| Q5 | one way to start a process, and no shell | `git grep --untracked -n -E 'os\.system\|Popen\|shell=True\|check_output\|subprocess\.call' -- src` |
| Q6 | everything launchd lives in one module | `git grep --untracked -n -E 'launchctl\|LaunchAgents\|LaunchDaemon\|plistlib\|plutil\|subprocess' -- src ':!src/docket/launchd.py'` |
| Q7 | no legacy or extra launchctl verb | `git grep --untracked -n -E 'kickstart\|asuser\|"load"\|"unload"\|"enable"\|"disable"\|"start"\|"stop"' -- src/docket/launchd.py` |
| Q8 | the install reads no secret itself | `git grep --untracked -n -E 'get_secret\|set_secret\|keyring\|secrets\.' -- src/docket/launchd.py` |
| Q9 | the module holds no clock, store or notifier | `git grep --untracked -n -E 'clock\|Store\|open_store\|notifier\|Notifier' -- src/docket/launchd.py` |

(In the table, `\|` is a `|` in the command.)

Three searches name their lines instead of printing nothing:

| # | Rule | Command | Must print |
|---|---|---|---|
| Q10 | the CLI still reads the clock four times | `git grep --untracked -c 'clock.now()' -- src/docket/cli.py` | `src/docket/cli.py:4` |
| Q11 | the plist carries exactly five variables | `git grep --untracked -n 'DOCKET_' -- src/docket/launchd.py` | exactly 5 lines, all inside `plan` |
| Q12 | only two launchctl verbs exist | `git grep --untracked -n -E 'bootout\|bootstrap' -- src/docket/launchd.py` | exactly 3 lines: `bootout` and `bootstrap` in `install`, `bootout` in `uninstall` |

## 6. Reasonable variations

These are correct even though the spec does not spell them out:

- Private helpers inside `launchd.py` for the folders, the modes or the plist write, in any shape, as long as `run_launchctl` stays the single seam and the modes and the order are as required.
- Creating the log files with `os.open(..., 0o600)` or with `touch()` followed by `chmod(0o600)`, and `chmod`ing an existing file either way, as long as no log is truncated.
- `f"{value.hour:02d}:{value.minute:02d}"` or `value.isoformat(timespec="minutes")` for the digest time, since both give `HH:MM`.
- Returning `Installed` built positionally or by keyword, and deriving `logs` from `log_paths` or from the data folder.
- Catching the refusals in `cli.py` in one `except` tuple or several, as long as each prints its own message to stderr and exits 1.
- Extra behaviour tests in `tests/unit/test_launchd_plan_more.py` or `tests/integration/test_launchd_install_more.py`.

A finding, not a variation: a second place that runs a process, a message that repeats `launchctl`'s own output, a plist written by string formatting, a sixth environment variable, any `launchctl` verb beyond `bootout` and `bootstrap`, or any test that can reach the real tool.

## 7. Verdict

Write `docs/reviews/phase-05j-launchd-install.md` in the form `docs/phase-conventions.md` gives (`# Review: Phase 5j`), then run `.venv/bin/python scripts/check_reports.py --phase 5j`; it must print `Reports OK.`
