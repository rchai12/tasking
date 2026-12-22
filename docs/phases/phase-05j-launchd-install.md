# Phase 5j: The launchd install

## Goal

Make the service start itself. `docket install` writes `~/Library/LaunchAgents/local.docket.plist`, which runs `docket run` at login and starts it again whenever it stops, and loads it with `launchctl bootstrap`; `docket uninstall` boots it out and removes the plist. The plist carries the five settings the install ran with, because a launchd agent inherits no shell environment, and sends the process's output to two private log files in the data folder. Nothing else changes: `docket run`, `docket status`, the API, the loop and the pruning job are untouched, and no test or probe ever reaches the real `launchctl` or the real `~/Library/LaunchAgents`. This is the last phase of Stage 5; Stage 4 still waits for the shared Discord service.

Sections: `core`. The `tooling` section runs in the full check.

Follow `docs/phase-conventions.md`. N is 2131, the tests the previous phase left passing.

Start: `.venv/bin/python -m pytest --no-cov -q --ignore=tests/unit/test_launchd_plan.py --ignore=tests/integration/test_launchd_install.py --ignore=tests/e2e/test_cli_install.py` must show **at least 2131 passed, 0 failed, 0 xfailed**. The three ignored files are this phase's new given test files; they cannot be imported until `docket.launchd` exists. No existing test is re-pinned by this phase. The architect has no shell, so 2131 is the verified count after Phase 5i and every number below is a floor, never an exact total. Confirm the real baseline with this command before you write any code and report the number you saw in your progress entry.

## Facts

- **The design already names launchd.** `docs/architecture.md:249`: "`docket run` runs the API, the reminder loop and the calendar queue in one process, as a launchd LaunchAgent with `RunAtLoad` and `KeepAlive`, like the email service. The Mac never sleeps." `docs/decisions.md:251` fixes 5j as "the launchd install"; `docs/roadmap.md:16` gives its test, "launchd restarts it after it is killed and nothing is lost", and asks its docs to say that "`docket clients add --replace` takes effect when the service restarts, since tokens are read once at startup". `docs/purpose-and-scope.md` says nothing about the install.
- **Nothing exists yet.** A search for `launchctl`, `LaunchAgent`, `plist` and `plistlib` across `src/`, `scripts/` and `tests/` finds no code: only the documentation lines above and `docs/architecture.md:212`, which is about the EventKit helper's own `Info.plist` (Stage 8). No CLI name is reserved: `cli.py` registers `version` (`:65`), `run` (`:70`), `serve` (`:78`), `status` (`:157`), `prune` (`:170`) and the groups `tasks`, `clients` and `mcp` (`:55-57`).
- **What the agent must run.** `docket run` is `cli.run` (`cli.py:71-75`), which calls `service.run_service(get_settings(), notifier=None, say=print)` and prints a refusal to stderr and exits 1 on a `ConfigError`, `KeychainUnavailable`, `ServeError` or `StoreError`. `run_service` checks `config.home_zone(settings)` first and `server.build_app(settings)` second (`service.py:19-20`), so an agent started without `DOCKET_TIME_ZONE` or without a client token exits 1 at once; with `KeepAlive` true launchd would restart it every `ThrottleInterval` seconds forever. That is why the install makes the same two checks before it writes anything.
- **The five settings.** `config.Settings` (`config.py:34-41`) reads `DOCKET_DATA_DIR` (default `~/Library/Application Support/docket`), `DOCKET_TIME_ZONE`, `DOCKET_WORK_MINUTES` (60), `DOCKET_WEB_PORT` (8767) and `DOCKET_DIGEST_TIME` (07:00) with the prefix `DOCKET_`; `get_settings()` is not cached and maps a bad value to `ConfigError` with a constant message (`config.py:80-88`). `DOCKET_DIGEST_TIME` is parsed by `parsing.parse_time` as exactly `HH:MM` (`config.py:43-51`), so `time.isoformat()` ("07:00:00") is not a value it would read back.
- **The token check already has a sentence.** `server.build_app` raises `ServeError(NO_CLIENTS_MESSAGE)` where `NO_CLIENTS_MESSAGE = "No clients yet: run docket clients add email."` (`server.py:9,16-19`) when `clients.client_tokens()` (`clients.py:35-42`) is empty. `client_tokens` reads the Keychain through `docket.keychain` and names the clients from `domain.API_CLIENTS` (`clients.py:6`), so the install needs no client name of its own.
- **Private files are made the same way everywhere.** `config.prepare_data_dir` does `mkdir(parents=True, exist_ok=True)` then `chmod(0o700)` (`config.py:97-100`); the store opens its database with `os.open(path, os.O_CREAT | os.O_RDWR, 0o600)` and then `chmod(0o600)` (`store.py:254-263`), which also fixes a file that already exists.
- **There is no logging.** A search for `logging`, `logger` and `basicConfig` across `src/` finds nothing; `cli.py:321` is the only writer to stderr and `print` the only writer to stdout. uvicorn runs with `access_log=False` and `log_level="warning"` (`server.py:29-38`). Without `StandardOutPath` and `StandardErrorPath` launchd discards everything the process says, including a refusal, so the two files are the only record of a failed start. `.gitignore:26-28` already ignores `logs/` and says why: "Logs can contain task titles and ids."
- **The tests can reach no real launchd.** `tests/conftest.py:64` points `HOME` at `tmp_path / "home"`, so `Path.home() / "Library" / "LaunchAgents"` is a throwaway directory in every test, and `:53-58` removes every `DOCKET_*` variable. `subprocess` is not blocked by any guard and no existing test replaces an external binary, so this phase's double is the first: it replaces `launchd.run_launchctl`, which the module calls by its global name, exactly as `tests/integration/test_service_prune.py:138` replaces `store.open_store`.
- **The package is scanned, not pinned.** `tests/integration/test_import_direction.py:20-25` and `tests/integration/test_closed_lists.py:45` walk `src/docket/*.py` at run time, so a new module is judged by them without any test being re-pinned: it must import at its top, add no cycle, import alone in a fresh interpreter, and spell out no closed list of its own. `tests/unit/test_tooling_boundary.py:18-19` only requires every name in `scripts/critical_modules.txt` to exist. No test anywhere lists the CLI's commands, so `install` and `uninstall` re-pin nothing.
- **Ruff.** `line-length = 100`, `select = ["E", "F", "I", "B", "UP"]`, first-party `docket`, `docket_tools`, `tests`, `extend-exclude = ["docs"]` (`pyproject.toml:33-42`), so the probe is not linted but the given tests are.

## Owner's decisions

**2026-12-22, in answer to this phase's eleven questions (the owner accepted the recommendation on every one):**

1. Two top-level commands, `docket install` and `docket uninstall`, not a `docket service` group.
2. The label is `local.docket`, so the plist is `~/Library/LaunchAgents/local.docket.plist`.
3. The modern verbs: `launchctl bootstrap gui/<uid> <plist>` and `launchctl bootout gui/<uid>/<label>`, not `load -w` and `unload -w`.
4. `KeepAlive = true`, `RunAtLoad = true` and `ThrottleInterval = 10`: the agent is started at login and started again after any exit, including the clean exit 0 that SIGTERM produces, which is what "launchd restarts it after it is killed" means.
5. `EnvironmentVariables` holds all five settings, resolved at install time, so the agent runs with exactly what the install saw and depends on no login shell.
6. Before it writes anything the install checks the home zone, that the `docket` program exists and that a client token exists, refusing the last with the existing `No clients yet: run docket clients add email.`. Tests use `fake_keychain`; nothing reads the real Keychain.
7. The logs are `<data_dir>/logs/docket.out.log` and `docket.err.log`, the folder `0700` and the files `0600`. No rotation and no `logging` module in this phase.
8. `docket status` is unchanged and learns nothing about launchd; `install` and `uninstall` print their own confirmation.
9. `install` is idempotent: it boots out an existing label, rewrites the plist and bootstraps again, so it doubles as the restart that picks up a new client token. `uninstall` boots out and deletes the plist, succeeds quietly when neither exists, and keeps the logs and the data folder.
10. The plist runs `Path(sys.executable).parent / "docket"`, refusing if that program is missing.
11. `docket install` prints the note that tokens are read at startup, so `docket clients add --replace` takes effect only when the service restarts; the text lives in `views`.

## Architect's decisions

- **Deciding and running are separate, as in 5i.** `docket.launchd` holds the policy (what the plist says, which paths, which checks, in which order) and one function, `run_launchctl`, is the only place a child process starts. Every test replaces that one function, so no test can reach the real tool by accident, and the module's own command line is pinned once, with `subprocess.run` replaced, without ever running `/bin/launchctl`.
- **`/bin/launchctl` by its absolute path**, not by `PATH`. The plist names an absolute program for the same reason: an agent has no shell and no `PATH` worth trusting.
- **The three checks come before the first write**, in the order zone, program, token, and the zone before the Keychain. The install then creates nothing on a machine where `docket run` could not start, which matters because `KeepAlive` would otherwise retry a refusal every ten seconds. The order is observable: a test that supplies no fake keychain still gets `ConfigError`, because the Keychain is never reached.
- **The install owns the log files, not launchd.** launchd creates a missing `StandardOutPath` with the user's umask, which is world-readable; the install creates both files `0600` first and never truncates an existing one, so a restart appends to a private file. The same `chmod` fixes a file an earlier launchd already made.
- **`bootout` before `bootstrap`, and its result ignored.** `bootstrap` refuses a label that is already loaded, so a reinstall must boot out first; that `bootout` fails whenever nothing is loaded, which is the normal first install, so its exit code says nothing and is not read. Only `bootstrap`'s code is a failure. `uninstall` boots out for the same reason and reads no code either, so a plist deleted by hand still stops the agent.
- **A failed `bootstrap` leaves the plist.** The file is written first and is correct; leaving it lets the owner retry `docket install` or load it by hand, and it is what the error message points at.
- **No output is read from `launchctl`.** `capture_output=True` with `check=False` keeps its text off the terminal and out of every message: a message names only the verb's label, never a library's words. A `launchctl` that hangs becomes the code `TIMED_OUT` after `LAUNCHCTL_SECONDS`, so the command refuses instead of printing a traceback.
- **`views` renders, `launchd` decides**, so `launchd` holds no sentence and `views` holds no path logic: the lines take the label and two paths as text, exactly as `views.prune_lines` takes counts and ids (Phase 5i, requirement 12), and `views` keeps importing nothing new.
- **`uninstall` needs no settings.** It derives everything from the label and `Path.home()`, so it still works when `DOCKET_TIME_ZONE` is gone, the venv moved or the data folder was deleted — the state in which an owner most wants to remove an agent.
- **The plist is data, not a template.** `plan` returns a plain dictionary of text, booleans and one integer, and `plistlib.dumps` writes it; nothing in this phase formats XML by hand, and a test can compare the whole plan in one assertion.
- **This phase is small** (12 requirements, one new module, two new `views` functions, two commands, 34 given test functions, about 110 implementation lines), which is deliberate: it is the last phase before Stage 4 and it is the only one whose real effect the owner can verify only by hand.

## Requirements

Each number is an acceptance criterion, cited as AC-n.

1. **The module and its names.** A new `src/docket/launchd.py`, listed in `scripts/critical_modules.txt`, importing only at its top, with exactly these public names:
   - `LABEL = "local.docket"`;
   - `LAUNCHCTL = "/bin/launchctl"`;
   - `LAUNCHCTL_SECONDS = 20`, the seconds a `launchctl` call may take;
   - `TIMED_OUT = 124`, the code a call that timed out reports;
   - `THROTTLE_SECONDS = 10`, the plist's `ThrottleInterval`;
   - `NO_PROGRAM_MESSAGE = "No docket program beside this interpreter."`;
   - `BOOTSTRAP_MESSAGE = f"launchctl could not load {LABEL}."`, that is `launchctl could not load local.docket.`;
   - `class LaunchdError(Exception)`;
   - a frozen dataclass `Installed` with exactly `label: str`, `plist: Path`, `program: Path`, `logs: Path`, in that order.
   It names no client, no state and no reminder kind, reads no clock, opens no store, prints nothing and holds no sentence shown to the owner.
2. **The paths and the targets.** In `launchd.py`:
   - `agent_path() -> Path` is `Path.home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"`;
   - `program_path() -> Path` is `Path(sys.executable).parent / "docket"`;
   - `log_paths(settings: Settings) -> tuple[Path, Path]` is `(settings.data_dir / "logs" / "docket.out.log", settings.data_dir / "logs" / "docket.err.log")`, in that order;
   - `domain_target() -> str` is `f"gui/{os.getuid()}"` and `service_target() -> str` is `f"{domain_target()}/{LABEL}"`.
   Each reads its answer when it is called, so a different `HOME`, interpreter or data folder gives a different path with no restart. `os`, `sys` and `subprocess` are imported whole and reached through the module (`os.getuid()`, `sys.executable`), never as bare names, so a test can replace each in one place.
3. **The plan.** `plan(settings: Settings, *, program: Path, zone: str) -> dict[str, object]` is pure and returns exactly these keys, whose values are text, booleans and one integer and nothing else (no `Path`, no `time`):
   | Key | Value |
   |---|---|
   | `Label` | `LABEL` |
   | `ProgramArguments` | `[str(program), "run"]` |
   | `RunAtLoad` | `True` |
   | `KeepAlive` | `True` |
   | `ThrottleInterval` | `THROTTLE_SECONDS` |
   | `WorkingDirectory` | `str(settings.data_dir)` |
   | `StandardOutPath` | the first of `log_paths(settings)`, as text |
   | `StandardErrorPath` | the second of `log_paths(settings)`, as text |
   | `EnvironmentVariables` | the five settings below, as text |

   `EnvironmentVariables` holds exactly `DOCKET_DATA_DIR` (`str(settings.data_dir)`), `DOCKET_TIME_ZONE` (the given `zone`, never `settings.time_zone`, which may be `None`), `DOCKET_WORK_MINUTES` and `DOCKET_WEB_PORT` (their numbers as text) and `DOCKET_DIGEST_TIME` as `HH:MM` with two digits each (`07:00`, `06:30`, `00:00`, `23:59`), which is what `config.Settings` reads back. No sixth variable, and no secret.
4. **The one child process.** `run_launchctl(*args: str) -> int` runs `subprocess.run([LAUNCHCTL, *args], capture_output=True, check=False, timeout=LAUNCHCTL_SECONDS)` and returns its `returncode`, except that a `subprocess.TimeoutExpired` returns `TIMED_OUT`. It reads no output, raises nothing, prints nothing, and is the only place in `src/` that starts a process. Every other function in the module reaches it by its global name, so one `monkeypatch.setattr` replaces it everywhere. The module imports `subprocess` whole and reaches `run`, `TimeoutExpired` and `CompletedProcess` through it (`import subprocess`, then `subprocess.run(...)`, never `from subprocess import run`): the given test and the probe replace `launchd.subprocess` rather than `subprocess.run`, so a direct binding would fail the test instead of quietly starting the real tool.
5. **What an install checks, before it writes anything.** `install(settings: Settings) -> Installed` does, in this order and before it creates a folder, a file or a process:
   1. `zone = config.home_zone(settings)`, through the module, letting `ConfigError` propagate;
   2. `program = program_path()`, raising `LaunchdError(NO_PROGRAM_MESSAGE)` when it is not an existing file;
   3. `clients.client_tokens()`, through the module, raising `ServeError(NO_CLIENTS_MESSAGE)` (both imported from `docket.server`) when it is empty, and letting `KeychainUnavailable` propagate.

   A refusal at any step leaves no data folder, no `logs` folder, no `~/Library/LaunchAgents` folder, no plist and no `launchctl` call.
6. **What an install makes.** After the checks, `install` prepares, in any order:
   - the data folder, through `config.prepare_data_dir(settings)` (`0700`);
   - `settings.data_dir / "logs"`, created if missing and set to `0700`;
   - both files of `log_paths(settings)`, created if missing and set to `0600`, **never truncated**: an existing log keeps every byte;
   - `agent_path().parent`, created if missing.
7. **What an install writes and loads.** `install` then writes `plistlib.dumps(plan(settings, program=program, zone=zone))` to `agent_path()`, replacing an existing file, and sets it to `0600`; calls `run_launchctl("bootout", service_target())` and **ignores its code**; calls `run_launchctl("bootstrap", domain_target(), str(agent_path()))` and raises `LaunchdError(BOOTSTRAP_MESSAGE)` when that code is not 0, leaving the plist in place; and otherwise returns `Installed(LABEL, agent_path(), program, settings.data_dir / "logs")`. Run twice it writes the same bytes, leaves exactly one file in that folder and runs `bootout` then `bootstrap` both times. No other `launchctl` verb is ever run, and no argument but the two targets and the plist path is ever passed.
8. **Uninstalling.** `uninstall() -> bool` takes no argument, reads no setting and no Keychain, calls `run_launchctl("bootout", service_target())` and ignores its code, then removes `agent_path()` if it is there. It returns whether a plist was removed: `True` after an install, `False` on a machine with none, in both cases without raising. It never touches the logs, the data folder or the database.
9. **The lines.** `src/docket/views.py` gains, with no new import:
   - `install_lines(label: str, plist: str, logs: str) -> list[str]`, returning exactly four lines: `Installed {label}: docket run starts at login and starts again if it stops.`, `Property list: {plist}`, `Logs: {logs}`, and the constant note `Tokens are read at startup; run docket install again after docket clients add --replace.`;
   - `uninstall_lines(label: str, removed: bool) -> list[str]`, returning exactly `[f"Removed {label}: docket run no longer starts at login."]` when `removed`, and `[f"{label} was not installed."]` when not.

   No line carries a title, a token, a `launchctl` message or the text of an exception.
10. **The commands.** `src/docket/cli.py` gains two top-level commands, taking no argument and no option:
    - `install` calls `launchd.install(get_settings())` through the module inside one `try`, prints each line of `views.install_lines(installed.label, str(installed.plist), str(installed.logs))` and exits 0; a `ConfigError`, `KeychainUnavailable`, `LaunchdError`, `ServeError` or `StoreError` prints its message to stderr and exits 1, through the existing `_fail`;
    - `uninstall` calls `launchd.uninstall()` through the module and prints each line of `views.uninstall_lines(launchd.LABEL, removed)`, exiting 0 whether or not anything was there.

    Neither reads the clock, opens the store or prints anything else; `git grep -c 'clock.now()' -- src/docket/cli.py` stays `4`.
11. **Same answers everywhere else.** `docket run`, `docket serve`, `docket status`, `docket prune`, the API, the reminder loop, the digest, the pruning job and every stored row are unchanged, and so is the schema: no migration, no new table, no new setting and no new dependency. `config.py`, `service.py`, `store.py`, `schema.py`, `reminders.py`, `pruning.py`, `problems.py`, `server.py`, `web.py`, `core.py` and `domain.py` are not edited. No existing test is re-pinned: the only test files that change are this phase's three given files, and only by their markers.
12. **Given markers.** The three given files carry 34 strict `xfail` markers, each with the reason `Phase 5j given test: remove this marker`: `tests/unit/test_launchd_plan.py` 11, `tests/integration/test_launchd_install.py` 13 and `tests/e2e/test_cli_install.py` 10, one per test function, each on a line of its own. Delete all 34 once requirements 1 to 11 are done, and change nothing else in those files: the `MARK` constants stay, even though nothing uses them afterwards. A strict marker on a passing test fails the run, so `check.py` tells you when. The finished state is that `git grep -n "reason=MARK" -- tests` finds nothing and `git diff HEAD --numstat` shows only removed lines in those three files. Then append the progress entry for `## Phase 5j: The launchd install (YYYY-MM-DD)` at the end of `docs/progress.md`.

## Given files

Already committed with this spec; never change them, except the markers of requirement 12.

| File | What it is |
|---|---|
| `tests/unit/test_launchd_plan.py` | The label, the paths, the targets, the plan, `run_launchctl`'s command line and the two `views` functions |
| `tests/integration/test_launchd_install.py` | `install` and `uninstall` against a throwaway home and data folder, with `run_launchctl` replaced |
| `tests/e2e/test_cli_install.py` | `docket install` and `docket uninstall` through the CLI, with `run_launchctl` replaced |
| `docs/verification/probe-05j.py` | The verifier's probe |

The given tests check that:

- the label is `local.docket` and the plist follows `HOME`, the program follows the running interpreter, and the two targets name the login session of `os.getuid()`;
- the logs are `docket.out.log` and `docket.err.log` in a `logs` folder of the data folder;
- the plan holds exactly the nine keys, with `RunAtLoad`, `KeepAlive`, `ThrottleInterval` 10 and the five environment variables, each setting as text, with the digest time as `HH:MM` for 07:00, 06:30, 00:00 and 23:59, and the whole plan survives `plistlib.dumps` and `loads` as XML;
- `run_launchctl` runs `/bin/launchctl` with `capture_output`, `check=False` and the timeout, returns the tool's own code, and turns a hang into `TIMED_OUT`;
- the four install lines and both uninstall lines read exactly as requirement 9 says;
- an install writes the plist, names the program, and runs `bootout` then `bootstrap` with the right targets;
- the plist, both logs, the `logs` folder and the data folder are private, and an existing log keeps its lines and becomes private;
- installing again rewrites the same bytes, leaves one file and loads it again;
- a missing zone is refused before the Keychain is read, a missing program before the Keychain, and an empty Keychain with `serve`'s own sentence, each leaving no folder, no plist and no `launchctl` call;
- a failed `bootstrap` is reported with the constant message and leaves the plist, while a failed `bootout` is not a failure at all;
- `uninstall` boots out, removes the plist, returns `True`, and keeps the logs and the data folder; with nothing installed it returns `False` quietly and needs no setting; after a plist deleted by hand it still boots out;
- only `bootout` and `bootstrap` are ever run, and `LAUNCHCTL` is `/bin/launchctl`;
- `docket install` prints the four lines and exits 0, writes the settings that command ran with, refuses without a zone, without a token and when `launchctl` cannot load it, and run twice leaves one agent;
- `docket uninstall` prints its line and exits 0 with and without an install, keeps both log files, and both commands are registered.

Given test count: **34** new test functions (41 cases: `test_launchd_plan.py` 11 functions and 17 cases; `test_launchd_install.py` 13 and 13; `test_cli_install.py` 10 and 11). Before you start, the three files cannot be imported (the Start command ignores them); no existing test is affected, so the baseline shows 0 xfailed.

## Tests to write

None are required: the given tests and the probe cover requirements 1 to 11 and every line and branch of the draft. If a private helper you add has a branch they miss, cover it in a new `tests/unit/test_launchd_plan_more.py` or `tests/integration/test_launchd_install_more.py`, never by changing a given test.

## Scope

| Path | Change |
|---|---|
| `src/docket/launchd.py` | create: requirements 1 to 8 |
| `src/docket/views.py` | edit: requirement 9's two functions and the note constant |
| `src/docket/cli.py` | edit: requirement 10's two commands and their imports |
| `scripts/critical_modules.txt` | edit: add `launchd.py` |
| `tests/unit/test_launchd_plan.py` | delete the 11 markers only |
| `tests/integration/test_launchd_install.py` | delete the 13 markers only |
| `tests/e2e/test_cli_install.py` | delete the 10 markers only |
| `tests/unit/test_launchd_plan_more.py`, `tests/integration/test_launchd_install_more.py` | create, only if you need them |
| `docs/progress.md` | append your entry |

## Out of scope

- Stage 4 and anything it brings: the shared Discord service's client, a notifier, any send, and any change to what `docket run` does once it is started.
- Any launchd knowledge in `docket status` or `problems.py`: no "installed", "loaded" or "not loaded" line, no `launchctl print`, no new problem code, no pid file and no check that the agent is actually running.
- Log rotation, truncation, size limits, a `docket logs` command, a `logging` module, any format for what the process prints, and any reading of the log files by the app.
- A restart, reload, start or stop command, `launchctl kickstart`, `enable`, `disable`, `load` or `unload`, a system agent in `/Library/LaunchDaemons`, a `LaunchDaemon`, `plutil` run by the app, and installing anything for another user or at boot rather than at login.
- Any option or flag on the two commands (`--force`, `--label`, `--program`, `--port`, `--dry-run`, `--print`), any setting (`DOCKET_LABEL`, `DOCKET_LAUNCH_AGENTS_DIR`) and any environment variable in the plist beyond the five.
- Any change to the schema, the store, `service.py`, `reminders.py`, `pruning.py`, `server.py`, `web.py`, `core.py`, `config.py` or `domain.py`; no migration and no dependency.
- Any change to a given file beyond the markers, to `AGENTS.md`, to `docs/architecture.md` or to any other design document.

## Rules that bite

- **Nothing in this phase may reach the real launchd.** No test, no helper and no probe may run `/bin/launchctl` or write under the owner's real `~/Library/LaunchAgents`: every test replaces `launchd.run_launchctl`, and `HOME` already points at `tmp_path` (`tests/conftest.py:64`). The owner runs the real install after verification.
- **One process starter.** `subprocess` appears in exactly one module, `launchd.py`, in exactly one function; no `os.system`, no `Popen`, no `shell=True`, and no second place that builds a command line.
- **Nothing leaves the machine**: no socket, no notifier, no Discord, no network of any kind. The install writes two folders, three files and one child process.
- **Error messages are constant text plus identifiers**: `No docket program beside this interpreter.`, `launchctl could not load local.docket.`, and `server`'s own `No clients yet: run docket clients add email.`. Never a title, a token, a `launchctl` message, a library's text or a path the owner did not give.
- **Secrets stay in the Keychain**: the install asks only whether `clients.client_tokens()` is empty and never prints, writes or passes a token; the plist holds no secret, which is why it may be read back in a test.
- **Private by default**: the data folder and the `logs` folder `0700`, the plist and both logs `0600`, and an existing file is `chmod`ed rather than replaced.
- **Time from one place**: `launchd.py` reads no clock at all, and `cli.py` keeps its four `clock.now()` calls.
- **Critical modules**: `launchd.py` (once listed) is critical, so every line and branch is covered, with no `pragma: no cover`, and `cli.py` keeps its full coverage (both are in the coverage gate). The two new `views` functions are covered by the given tests, both branches of `uninstall_lines` included, so they need no test of their own.
- **The package is walked by tests**: import at the module top only, no cycle, and the module must import alone in a fresh interpreter (`tests/integration/test_import_direction.py`).
- If you stop before finishing, still write the progress entry with a `Stopped:` first follow-up (`docs/phase-conventions.md`, "When you stop").
- Commands start with `.venv/bin/python`; no bare `python3`, `pytest` or `ruff`.

## Acceptance

| Command | Must show |
|---|---|
| `.venv/bin/python -m pytest --no-cov -q --ignore=tests/unit/test_launchd_plan.py --ignore=tests/integration/test_launchd_install.py --ignore=tests/e2e/test_cli_install.py` (before you start) | at least `2131 passed`, 0 failed, 0 xfailed |
| `.venv/bin/python scripts/check.py --first core` | last line `All checks passed.`; summary lists `tests (core): passed`; at least 2172 passed, 0 failed, 0 skipped, 0 xfailed |
| `.venv/bin/python -m pytest tests/unit/test_launchd_plan.py tests/integration/test_launchd_install.py tests/e2e/test_cli_install.py --no-cov -q` | at least `41 passed`, 0 failed |
| `.venv/bin/python -m coverage report --include=src/docket/launchd.py,src/docket/cli.py --fail-under=100`, right after `check.py` | exit 0, `TOTAL` at `100%` |
| `.venv/bin/python docs/verification/probe-05j.py` | last line `FAILURES 0` |
| `grep -c "^## Phase 5j: " docs/progress.md` | `1` |
| `.venv/bin/python scripts/check_reports.py --phase 5j` | `Reports OK.` |
| `git diff HEAD --stat -- docs/verification/probe-05j.py tests/notifier_cases.py tests/loop_cases.py tests/fakes.py tests/support.py tests/conftest.py tests/sections.toml docs/reviews AGENTS.md pyproject.toml scripts/check.py scripts/tooling_modules.txt src/docket/config.py src/docket/service.py src/docket/server.py src/docket/store.py src/docket/schema.py src/docket/reminders.py src/docket/pruning.py src/docket/problems.py src/docket/core.py src/docket/domain.py src/docket/web.py` | no output |
| `git grep -n "reason=MARK" -- tests` | no output: all 34 markers are gone (the `MARK` constants stay, so do not grep for the reason text) |
| `git diff HEAD --numstat -- tests/unit/test_launchd_plan.py tests/integration/test_launchd_install.py tests/e2e/test_cli_install.py` | `0	11`, `0	13` and `0	10` for those paths, in that order: pure deletions, because each marker is a line of its own |
| `git status --short` | only the Scope paths |

### Searches

Each prints nothing.

```zsh
git grep --untracked -n -E 'import (socket|ssl|http|urllib|requests|httpx)([^A-Za-z_]|$)|from (socket|ssl|http|urllib|requests|httpx)([^A-Za-z_]|$)' -- src
git grep --untracked -n -E 'print\(|logging|logger|warnings\.warn' -- src ':!src/docket/cli.py'
git grep --untracked -n -E 'datetime\.now|datetime\.utcnow|date\.today|time\.time\(|from docket\.(clock|ids) import' -- src ':!src/docket/clock.py'
git grep --untracked -n -E 'pragma: no cover|noqa' -- src/docket/launchd.py src/docket/views.py src/docket/cli.py
git grep --untracked -n -E 'os\.system|Popen|shell=True|check_output|subprocess\.call' -- src
git grep --untracked -n -E 'launchctl|LaunchAgents|LaunchDaemon|plistlib|plutil|subprocess' -- src ':!src/docket/launchd.py'
git grep --untracked -n -E 'kickstart|asuser|"load"|"unload"|"enable"|"disable"|"start"|"stop"' -- src/docket/launchd.py
git grep --untracked -n -E 'get_secret|set_secret|keyring|secrets\.' -- src/docket/launchd.py
git grep --untracked -n -E 'clock|Store|open_store|notifier|Notifier' -- src/docket/launchd.py
```

Three searches name their lines instead of printing nothing:

```zsh
git grep --untracked -c 'clock.now()' -- src/docket/cli.py
git grep --untracked -n 'DOCKET_' -- src/docket/launchd.py
git grep --untracked -n -E 'bootout|bootstrap' -- src/docket/launchd.py
```

The first must print `src/docket/cli.py:4`: the four commands that read the clock today still read it once each, and neither new command reads it. The second must print exactly five lines, one per environment variable the plist carries, all inside `plan` (requirement 3), so no sixth variable reaches the agent. The third must print exactly three lines: `bootout` in `install`, `bootstrap` in `install` and `bootout` in `uninstall`, which is every `launchctl` verb the app can run.
