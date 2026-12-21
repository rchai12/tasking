# Phase 5g: docket run

## Goal

Start Stage 5's service: one `docket run` process that serves the intake API and, once a notifier exists, runs the reminder loop beside it, and that stops both parts cleanly on SIGTERM or SIGINT. Until Stage 4 brings the shared Discord service's client there is no notifier, so `docket run` serves the API and says reminders wait for Discord; the loop is wired and tested with the fake notifier now. The digest time becomes the `DOCKET_DIGEST_TIME` setting. Alerts are Phase 5h, the pruning job 5i and the launchd install 5j.

Sections: `core`. The `tooling` section runs in the full check.

Follow `docs/phase-conventions.md`. N is 1995, the tests the previous phase left passing.

Start: `.venv/bin/python -m pytest --no-cov -q --ignore=tests/integration/test_service.py --ignore=tests/e2e/test_cli_run.py --ignore=tests/unit/test_settings_digest_time.py` must show `1995 passed`. The ignored files are this phase's new given test files.

## Facts

- `docket serve` (`cli.py` line 67) calls `server.build_app(settings)` (client tokens from the Keychain, then a store check; `ServeError(NO_CLIENTS_MESSAGE)`, `KeychainUnavailable` or `StoreError`) and then `server.run_app(app, port)`, which runs uvicorn on 127.0.0.1 and blocks until uvicorn stops. `serve` needs no time zone. `cli.py` imports `run_app` by name, so a test that replaces `server.run_app` does not reach `docket serve`.
- `reminders.run_loop(store, notifier, *, zone, at, stop)` runs passes until `stop.is_set()`, waiting 30 seconds on `stop.wait(30)` after each; a `threading.Event` is a stop. It records each pass in `loop_status` (Phase 5f) and catches `Exception` inside each half and while recording.
- A `Store`'s SQLite connection works only in the thread that opened it. `store.open_store(settings)` prepares the data folder and opens the store; a `Store` is a context manager.
- uvicorn 0.54 (`uvicorn/server.py`, `capture_signals`) catches SIGTERM and SIGINT while it serves, then restores the handlers that were installed before it started and raises each caught signal again with `signal.raise_signal`. A spike measured it on 127.0.0.1: with Python's default handlers, SIGTERM ends the process with exit code 143 before any `finally` after `uvicorn.run` runs; with a handler installed before `uvicorn.run` that only sets an event, the process returns from `uvicorn.run`, runs its `finally` and exits 0.
- `config.Settings` reads `DOCKET_*` variables; `get_settings()` names the first bad field in `_FIELD_MESSAGES` order and otherwise says `Invalid docket settings.`; `home_zone(settings)` raises `ConfigError("DOCKET_TIME_ZONE is not set")`. `parsing.parse_time(value)` accepts exactly `[0-9]{2}:[0-9]{2}` that `time.fromisoformat` reads, else `ParseError` (a `ValueError`).
- The digest is sent at 07:00 home time (decided Nov 14); today each caller of `run_loop` passes it.
- A throwaway draft added 75 lines (a 51-line `service.py`; `config` 13, `cli` 10, `critical_modules.txt` 1). With it the full suite passed (2029) and `service.py`, `config.py` and `cli.py` were covered at 100% with branches.

## Owner's decisions

- **Stage 5's order (2026-11-23):** 5g `docket run`; 5h alerts and problems, shown by `docket status`; 5i the daily pruning job; 5j the launchd install.
- **No notifier before Stage 4 (2026-11-23):** `docket run` serves the API now; the loop is wired and tested with the fake notifier but starts only when a notifier is given, which Stage 4 does. Reminders that come due meanwhile go out then as the designed one "Missed while docket was offline" message per task.

## Architect's decisions

- **`docket serve` stays** as it is, for running the API alone; `docket run` is the service.
- **`docket run` needs the home zone** even while the loop waits, so Stage 4 does not change what it needs to start. The zone is checked first, before the data folder or the Keychain is touched.
- **The loop runs in a second thread named `docket-loop`, the API in the main thread**, because uvicorn takes signals only in the main thread. The loop thread opens its own store, since a connection works only in its own thread.
- **The service owns the stop.** Around the server it installs a SIGTERM and SIGINT handler that only sets the loop's stop event, so uvicorn shuts down, the loop finishes its pass and returns, and the process exits 0. The earlier handlers are restored on the way out, whatever ended the server.
- **A loop that ends on an error leaves the API serving.** An `Exception` in the loop thread (only a store that cannot open, since `run_loop` catches the rest) ends the thread silently: no traceback, no text. `docket status` then says the loop is not running, and 5h turns that into an alert.
- **Lines.** `run_service` says `Serving on http://127.0.0.1:<port>` once the checks pass and, with no notifier, `Reminders are not sent until Discord is connected.` (`service.NO_NOTIFIER_LINE`); a caller passes `say`, which the CLI makes `print`.
- **`DOCKET_DIGEST_TIME`** is `HH:MM` through `parsing.parse_time`, defaulting to 07:00, with `DIGEST_TIME_MESSAGE = "DOCKET_DIGEST_TIME must be HH:MM"` named after every other setting's message.

## Requirements

1. **Setting.** `config.Settings` gains `digest_time: time`, default `time(7)`, read from `DOCKET_DIGEST_TIME` as `HH:MM` with two ASCII digits each (00:00 to 23:59, nothing else) through `parsing.parse_time`; a `time` given directly is kept. `config.DIGEST_TIME_MESSAGE = "DOCKET_DIGEST_TIME must be HH:MM"` is added to the end of `_FIELD_MESSAGES`, so it is named only when no other field is bad.
2. **Module.** A new `src/docket/service.py`, listed in `scripts/critical_modules.txt`, with `LOOP_THREAD = "docket-loop"`, `NO_NOTIFIER_LINE = "Reminders are not sent until Discord is connected."` and `run_service(settings: Settings, *, notifier: Notifier | None, say: Callable[[str], None]) -> None`.
3. **Checks first.** `run_service` calls `config.home_zone(settings)`, then `server.build_app(settings)`, each through its module, and lets their errors propagate. Before both pass it says nothing, installs no handler, starts no thread and serves nothing.
4. **Stop handlers.** After the checks it installs, for SIGTERM and SIGINT, one handler that only sets a `threading.Event` (the loop's stop), and restores each signal's earlier handler before it returns or raises, whatever ended the server.
5. **Serving.** It says `Serving on http://127.0.0.1:<settings.web_port>`; with `notifier` `None` it then says `NO_NOTIFIER_LINE` and starts no thread. With a notifier it starts one thread named `LOOP_THREAD`, which opens its own store with `store.open_store(settings)` (through the module, inside the thread) and runs `reminders.run_loop(store, notifier, zone=<the home zone>, at=settings.digest_time, stop=<the event>)`. Then it calls `server.run_app(app, settings.web_port)` through the module.
6. **Stopping.** When `server.run_app` returns or raises, `run_service` sets the event and joins the loop thread before it returns or re-raises; nothing it started is left running.
7. **A failing loop.** An `Exception` raised in the loop thread ends that thread and is dropped: nothing reaches `threading.excepthook`, stdout or stderr, and the server goes on.
8. **Command.** `docket run` calls `service.run_service(get_settings(), notifier=None, say=print)`. A `ConfigError`, `KeychainUnavailable`, `ServeError` or `StoreError` prints its message to stderr and exits 1, as `docket serve` does; otherwise it exits 0 when the server stops, by SIGTERM or SIGINT included.
9. **Same answers.** `docket serve`, `docket status`, the API, the loop and every stored row are unchanged. Every existing test passes unchanged.
10. **Given markers**: `tests/unit/test_settings_digest_time.py` carries 3 strict `xfail` markers, `tests/e2e/test_cli_run.py` 3 and `tests/integration/test_service.py` 7, each with a reason starting `Phase 5g given test: remove this marker`, one line each. Delete all 13 once requirements 1 to 9 are done, and nothing else in those files. A strict marker on a passing test fails the run, so `check.py` tells you when. Then append the progress entry for `## Phase 5g: docket run (YYYY-MM-DD)` at the end of `docs/progress.md`.

## Given files

Already committed with this spec; never change them, except the markers of requirement 10.

| File | What it is |
|---|---|
| `tests/unit/test_settings_digest_time.py` | Tests for `DOCKET_DIGEST_TIME` |
| `tests/integration/test_service.py` | Tests for `run_service`, with the fake notifier and `server.run_app` replaced |
| `tests/e2e/test_cli_run.py` | Tests for `docket run`, with `uvicorn.run` replaced |
| `docs/verification/probe-05g.py` | The verifier's probe |

The given tests check that:

- the digest time defaults to 07:00, reads four good values, and refuses nine bad ones with the constant message and no cause; a bad port is still named before a bad digest time (a guard that passes today);
- with no notifier only the API runs, the two lines are said and no pass is recorded;
- with a notifier the loop runs beside the API in its own thread, takes the digest time from the setting (a slot passed, a slot ahead, the default), records its pass and is gone when the server returns;
- the loop opens its own store in the `docket-loop` thread, and a loop whose store cannot open leaves the server running with nothing printed and nothing reaching `threading.excepthook`;
- SIGTERM and SIGINT during serving end the loop, and the earlier handlers are restored after a stop and after a server that raises;
- a missing zone or no client refuses before anything is said, served or installed;
- `docket run` prints the two lines and serves on 127.0.0.1:8767, and refuses each of six bad starts with its message, leaving no data folder when the zone is missing.

Given test count: **34** new (`test_settings_digest_time.py`: 4 functions, 15 tests; `test_service.py`: 7 functions, 11 tests; `test_cli_run.py`: 3 functions, 8 tests). Before you start, they show 33 xfailed and 1 passed: `test_a_bad_digest_time_is_named_after_every_other_setting`.

## Tests to write

None are required: the given tests and the probe cover requirements 1 to 9 and every line and branch of the draft. If a helper you add has a branch they miss, cover it in a new `tests/integration/test_service_more.py`, never by changing a given test.

## Scope

| Path | Change |
|---|---|
| `src/docket/service.py` | create: requirements 2 to 7 |
| `src/docket/config.py` | edit: requirement 1 |
| `src/docket/cli.py` | edit: requirement 8 |
| `scripts/critical_modules.txt` | edit: add `service.py` |
| `tests/unit/test_settings_digest_time.py` | delete the 3 markers only |
| `tests/integration/test_service.py` | delete the 7 markers only |
| `tests/e2e/test_cli_run.py` | delete the 3 markers only |
| `tests/integration/test_service_more.py` | create, only if you need it |
| `docs/progress.md` | append your entry |

## Out of scope

- A notifier, the shared Discord service's client, and any send (Stage 4).
- Alerts, problems and any change to `docket status` (5h); the pruning job (5i); a launchd property list or install command (5j).
- Any change to `docket serve`, `server.py`, `reminders.py`, the store or the schema; no migration.
- Restarting a loop thread that ended, a join timeout, a daemon thread, or any logging.
- Any change to a given file beyond the markers, `AGENTS.md` or the design docs.

## Rules that bite

- **Network**: the API listens only on 127.0.0.1, through `server.run_app`; nothing else connects anywhere.
- **Error messages are constant text**: `docket run` prints only the existing messages and the two lines; a loop error prints nothing.
- **Secrets**: client tokens are read only by `server.build_app`, through `docket.keychain`; none is printed.
- **Time from one place**: `service.py` reads no clock; the loop reads it through `clock.now()`.
- **Critical modules**: `config.py` and `service.py` (once listed) are critical; every line and branch is covered, with no `pragma: no cover`.
- If you stop before finishing, still write the progress entry with a `Stopped:` first follow-up (`docs/phase-conventions.md`, "When you stop").
- Commands start with `.venv/bin/python`; no bare `python3`, `pytest` or `ruff`.

## Acceptance

| Command | Must show |
|---|---|
| `.venv/bin/python -m pytest --no-cov -q --ignore=tests/integration/test_service.py --ignore=tests/e2e/test_cli_run.py --ignore=tests/unit/test_settings_digest_time.py` (before you start) | `1995 passed` |
| `.venv/bin/python scripts/check.py --first core` | last line `All checks passed.`; summary lists `tests (core): passed`; at least 2029 passed, 0 failed, 0 skipped |
| `.venv/bin/python -m pytest tests/unit/test_settings_digest_time.py tests/integration/test_service.py tests/e2e/test_cli_run.py --no-cov -q` | `34 passed` |
| `.venv/bin/python -m coverage report --include=src/docket/service.py,src/docket/config.py,src/docket/cli.py --fail-under=100`, right after `check.py` | exit 0, `TOTAL` at `100%` |
| `.venv/bin/python docs/verification/probe-05g.py` | last line `FAILURES 0` |
| `grep -c "^## Phase 5g: " docs/progress.md` | `1` |
| `.venv/bin/python scripts/check_reports.py --phase 5g` | `Reports OK.` |
| `git diff HEAD --stat -- docs/verification/probe-05g.py tests/notifier_cases.py tests/fakes.py tests/support.py tests/conftest.py tests/sections.toml docs/reviews AGENTS.md pyproject.toml scripts/check.py scripts/tooling_modules.txt src/docket/server.py src/docket/reminders.py src/docket/store.py src/docket/schema.py src/docket/parsing.py` | no output |
| `git diff HEAD --numstat -- tests/unit/test_settings_digest_time.py tests/integration/test_service.py tests/e2e/test_cli_run.py` | `0	3	tests/unit/test_settings_digest_time.py`, `0	7	tests/integration/test_service.py` and `0	3	tests/e2e/test_cli_run.py` (the markers, nothing else) |
| `git status --short` | only the Scope paths |

### Searches

Each prints nothing.

```zsh
git grep --untracked -n -E 'import (socket|ssl|http|urllib|requests|httpx)([^A-Za-z_]|$)|from (socket|ssl|http|urllib|requests|httpx)([^A-Za-z_]|$)' -- src
git grep --untracked -n -E 'print\(|logging|logger|warnings\.warn' -- src ':!src/docket/cli.py'
git grep --untracked -n -E 'datetime\.now|datetime\.utcnow|date\.today|time\.time\(|from docket\.(clock|ids) import' -- src ':!src/docket/clock.py'
git grep --untracked -n -E 'pragma: no cover|noqa' -- src/docket/service.py src/docket/config.py src/docket/cli.py
git grep --untracked -n -E 'signal\.signal\(|threading\.Thread\(' -- src ':!src/docket/service.py'
git grep --untracked -n -E 'daemon|excepthook|\.join\([^)]' -- src/docket/service.py
git grep --untracked -n -E 'from docket\.(server|store|reminders|config) import (build_app|run_app|open_store|run_loop|home_zone)' -- src/docket/service.py
```
