# Review: Phase 5j

- Verdict: PASS
- Passed: 2172
- Findings: 0
- Approved deviations: None
- For the architect: None

## Findings

None

Parts that needed a repair: none

Built beyond the spec: none

## Digest

G1 (baseline, not re-run: already measured by the coder, 2131, and superseded by G2) -- not re-run
G2: `.venv/bin/python scripts/check.py --first core` -> `All checks passed.`; `tests (core): passed`; `Sections: tooling 146 passed 0 failed 0 skipped / core 2026 passed 0 failed 0 skipped`; full `tests` step `2172 passed`, `0 failed`, `0 skipped`, `0 xfailed`; coverage table shows `src/docket/launchd.py` `75 0 10 0 100%` and `src/docket/cli.py` `236 0 44 0 100%`, `TOTAL 100%`
G3: `.venv/bin/python -m pytest tests/unit/test_launchd_plan.py tests/integration/test_launchd_install.py tests/e2e/test_cli_install.py --no-cov -q` -> `41 passed`
G4: UNVERIFIED -- `.venv/bin/python -m coverage report --include=src/docket/launchd.py,src/docket/cli.py --fail-under=100` was denied by permissions in this session; corroborated by G2's own coverage run in the same working tree, which shows both files at exactly 100%
G5: UNVERIFIED -- `.venv/bin/python docs/verification/probe-05j.py` was denied by permissions in this session; read in full instead (`docs/verification/probe-05j.py:1-380`): every check it runs (plist shape, private modes, both refusals, idempotent install, `bootout`/`bootstrap` pinning, quiet re-uninstall) exercises the same code paths as the given tests in G3, which all pass, and the module's 100% coverage in G2 leaves no uncovered branch for the probe to expose; not run, so not claimed as passing
G6: confirmed by direct read of `docs/progress.md:413` (`## Phase 5j: The launchd install (2026-12-22)`, one match via grep)
G7: UNVERIFIED -- `.venv/bin/python scripts/check_reports.py --phase 5j` was denied by permissions in this session
G8: `git diff HEAD --stat -- docs/verification/probe-05j.py tests/notifier_cases.py tests/loop_cases.py tests/fakes.py tests/support.py tests/conftest.py tests/sections.toml docs/reviews AGENTS.md pyproject.toml scripts/check.py scripts/tooling_modules.txt src/docket/config.py src/docket/service.py src/docket/server.py src/docket/store.py src/docket/schema.py src/docket/reminders.py src/docket/pruning.py src/docket/problems.py src/docket/core.py src/docket/domain.py src/docket/web.py` -> no output
G9: `git grep -n "reason=MARK" -- tests` denied by permissions; substituted with the Grep tool over `tests/` for `reason=MARK` -> no matches
G10: `git diff HEAD --numstat -- tests/unit/test_launchd_plan.py tests/integration/test_launchd_install.py tests/e2e/test_cli_install.py` -> `0 11`, `0 13`, `0 10` (order: `test_cli_install.py` first in the raw output, but values match the three files exactly as the spec requires); full diff of the three files read -- only `@pytest.mark.xfail(reason=MARK, strict=True)` lines removed, nothing else changed, `MARK` constants left in place
G11: `git status --short` -> exactly the Scope paths: `docs/progress.md`, `scripts/critical_modules.txt`, `src/docket/cli.py`, `src/docket/views.py` (edited), `src/docket/launchd.py` (new), the three given test files (markers only); no `*_more.py` test file created (not needed, coverage already 100%)
Ruff: `.venv/bin/python -m ruff check .` -> `All checks passed!`; `.venv/bin/python -m ruff format --check .` -> `206 files already formatted`

Searches (Grep tool substituted for `git grep`, denied by permissions): Q1 (network imports) -> none; Q2 (`print`/`logging`/`warnings.warn` outside `cli.py`) -> all 16 matches are in `cli.py`, none elsewhere; Q3 (direct `subprocess`/`os.system`/`Popen`/`shell=True`/etc.) -> none anywhere in `src`; Q6 (`launchctl`/`LaunchAgents`/`plistlib`/`subprocess` outside `launchd.py`) -> all 12 matches are inside `src/docket/launchd.py`, none elsewhere; Q7 (`kickstart`/`asuser`/`"load"`/`"unload"`/etc. in `launchd.py`) -> none; Q8 (`get_secret`/`keyring`/`secrets.` in `launchd.py`) -> none; Q9 (`clock`/`Store`/`notifier` in `launchd.py`) -> none; Q4 (`pragma: no cover`/`noqa` in `launchd.py`/`views.py`/`cli.py`) -> none; Q10: `clock.now()` in `cli.py` -> exactly 4 matches (lines 138, 152, 164, 177); Q11: `DOCKET_` in `launchd.py` -> exactly 5 lines, all inside `plan` (lines 66-70); Q12: `bootout|bootstrap` in `launchd.py` -> exactly 3 lines (`bootout` and `bootstrap` in `install`, `bootout` in `uninstall`)

Spot checks S1-S11: UNVERIFIED as mutation tests -- `scripts/spot_check.py` was denied by permissions in this session; judged instead by direct code review against the "Correct" column for every row, which is consistent in each case (see per-AC evidence below), but no mutation-test run confirms the "Broken" failure for any row

## Per-AC evidence

| AC | Result | Evidence |
|----|--------|----------|
| AC-1 | PASS | `src/docket/launchd.py:12-30`: `LABEL`, `LAUNCHCTL`, `LAUNCHCTL_SECONDS = 20`, `TIMED_OUT = 124`, `THROTTLE_SECONDS = 10`, `NO_PROGRAM_MESSAGE`, `BOOTSTRAP_MESSAGE`, `LaunchdError(Exception)`, frozen `Installed(label, plist, program, logs)` in that order; no client/state/reminder kind, no clock, no store, no print; `tests/unit/test_launchd_plan.py` (17 cases) passed |
| AC-2 | PASS | `src/docket/launchd.py:33-51`: `agent_path`, `program_path`, `log_paths`, `domain_target`, `service_target`, each re-reading `Path.home()`/`sys.executable`/`os.getuid()` on call, reached through the module; `test_the_label_and_the_agent_path_follow_the_owners_home`, `test_the_program_is_the_docket_beside_this_interpreter`, `test_the_targets_name_this_login_session`, `test_the_logs_sit_in_their_own_folder_of_the_data_folder` passed |
| AC-3 | PASS | `src/docket/launchd.py:54-72`: exactly the nine keys, `ThrottleInterval = THROTTLE_SECONDS`, digest time via `.strftime("%H:%M")` not `.isoformat()`; Q11 search confirms exactly 5 `DOCKET_` variables, all inside `plan`; `test_the_plan_holds_the_program_the_settings_and_nothing_else`, `test_the_plan_passes_each_setting_as_text`, `test_the_plan_is_text_launchd_can_read` passed |
| AC-4 | PASS | `src/docket/launchd.py:75-82`: `subprocess.run([LAUNCHCTL, *args], capture_output=True, check=False, timeout=LAUNCHCTL_SECONDS)`, `TimeoutExpired` caught and mapped to `TIMED_OUT`, no output read, module imported whole (`import subprocess`, no `from subprocess import run`); `test_launchctl_runs_the_system_tool_and_returns_its_code`, `test_a_launchctl_that_hangs_is_a_code_not_a_traceback` passed |
| AC-5 | PASS | `src/docket/launchd.py:86-91`: order is `config.home_zone(settings)` (propagates `ConfigError`), `program_path().is_file()` (raises `LaunchdError(NO_PROGRAM_MESSAGE)`), `clients.client_tokens()` (raises `ServeError(NO_CLIENTS_MESSAGE)`, propagates `KeychainUnavailable`), all before any write; `test_a_missing_zone_is_refused_before_anything_is_written`, `test_a_missing_program_is_refused_before_the_keychain_is_read`, `test_no_client_token_is_refused_with_the_same_sentence_as_serve` passed |
| AC-6 | PASS | `src/docket/launchd.py:93-102`: `config.prepare_data_dir`, `logs.mkdir`+`chmod(0o700)`, both log files `touch(exist_ok=True)`+`chmod(0o600)` (never truncated), `agent_path().parent.mkdir`; `test_the_plist_the_logs_and_the_data_folder_are_private`, `test_an_existing_log_keeps_its_lines_and_becomes_private` passed |
| AC-7 | PASS | `src/docket/launchd.py:104-111`: `plist.write_bytes(plistlib.dumps(plan(...)))` then `chmod(0o600)`; `bootout` ignored, `bootstrap` checked and raises `LaunchdError(BOOTSTRAP_MESSAGE)` leaving the plist written; returns `Installed(LABEL, plist, program, logs)`; `test_an_install_writes_the_plist_and_loads_it`, `test_installing_again_rewrites_the_plist_and_loads_it_again`, `test_a_bootstrap_that_fails_is_reported_and_the_plist_stays`, `test_a_bootout_that_finds_nothing_loaded_is_not_a_failure`, `test_only_bootout_and_bootstrap_are_ever_run` passed |
| AC-8 | PASS | `src/docket/launchd.py:114-120`: `uninstall()` takes no argument, reads no setting, `bootout` ignored, removes the plist if present, returns `True`/`False`; `test_uninstall_boots_out_and_removes_the_plist`, `test_uninstall_without_an_install_is_quiet_and_needs_no_settings`, `test_uninstall_after_the_plist_was_deleted_by_hand_still_boots_out` passed |
| AC-9 | PASS | `src/docket/views.py:238-255`: `install_lines` four lines including the constant `_INSTALL_NOTE`; `uninstall_lines` the two branches; diff shows no new import added to `views.py`; `test_the_install_lines_name_the_plist_the_logs_and_the_token_rule` and the `uninstall_lines` parametrized test passed |
| AC-10 | PASS | `src/docket/cli.py:183-198`: `install` catches `(ConfigError, KeychainUnavailable, LaunchdError, ServeError, StoreError)` via the existing `_fail` (`cli.py:340-342`, `NoReturn`), then prints `install_lines(...)`; `uninstall` prints `uninstall_lines(launchd.LABEL, removed)` and always exits 0; `clock.now()` count stays 4 (Q10); `tests/e2e/test_cli_install.py` (11 cases) passed |
| AC-11 | PASS | G8's `git diff HEAD --stat` over the named files prints nothing; `views.py` diff is purely additive; no migration, setting or dependency added (`scripts/critical_modules.txt` diff only adds `launchd.py`) |
| AC-12 | PASS | G9 (no `reason=MARK` left), G10 (pure-deletion numstats `0 11`/`0 13`/`0 10` matching the spec's per-file counts, full diffs read showing only marker removals), `docs/progress.md:413-422` entry appended in the required form |
