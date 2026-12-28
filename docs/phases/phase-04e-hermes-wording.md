# Phase 4e: Hermes in the server's own words

## Goal

Three strings, no behaviour. The MCP server's `INSTRUCTIONS`, the server module's docstring and the
`docket mcp serve` help line still name Conductor, the `langgraph` project the owner retired on
2026-12-28. This phase replaces them with text that names Hermes as the one agent that calls the
app and relays what the owner approved, keeps the stdio transport honestly described as having no
client today, and leaves every tool, schema, hint, argument, refusal code and identifier exactly as
it is. The word "Conductor" then appears nowhere under `src/`.

Sections: `core`.

Follow `docs/phase-conventions.md`. N is 2360, the total of Phase 4d's review
(`docs/reviews/phase-04d-snooze-reminders.md:4`).

Start: `.venv/bin/python -m pytest --no-cov -q` shows at least `2357 passed, 7 xfailed` with no
`--ignore`. All seven given tests are strict `xfail` today: three are existing tests re-pinned to
the new `INSTRUCTIONS` text, and four are new. 2360 of today's tests minus those three re-pins is
2357 passing; the seven marked ones are the 7 xfailed, so 2364 are collected. No given test adds a
parametrize case, so N stays 2360. Confirm that line before you change anything, and say so in your
progress entry.

## Facts

- **The one string every client sees.** `src/docket/mcp_server/server.py:18-26` defines
  `INSTRUCTIONS` as seven adjacent literals; `:21` reads
  `"change_deadline and plan_work_time change tasks once Conductor's step is approved, and each "`.
  It reaches the client through `build_server` at `src/docket/mcp_server/server.py:451`:
  `server = MCPServer(name=SERVER_NAME, instructions=INSTRUCTIONS, log_level="CRITICAL")`. Both
  transports build their server there, so one edit serves HTTP and stdio alike.
- **Three test files hold a byte-identical copy** of that text and compare it with `==`. In the
  given files, where each now carries the new text and one more constant, they are
  `tests/integration/test_mcp_claims.py:20-29` (asserted at `:130`),
  `tests/integration/test_mcp_snooze.py:19-28` (`:118`) and
  `tests/integration/test_mcp_edits.py:18-27` (`:106`). A fourth place,
  `tests/integration/test_mcp_server.py:49-53`, compares the built server against the module's own
  constant, so it follows the new text by itself and needs no re-pin.
- **"Conductor" survives in exactly two places under `src/`**:
  `src/docket/mcp_server/server.py:21` (inside `INSTRUCTIONS`) and `src/docket/cli.py:94`
  (`"""Serve the read tools to Conductor over stdio."""`). Nothing else in the package names it.
- **Two more strings are stale for another reason.** `src/docket/mcp_server/server.py:1` says
  `"""The docket MCP server: read tools over stdio."""`, which was true at Phase 6a and is now
  wrong twice over: the module defines thirteen tools, nine of which write, and 4a added the HTTP
  transport beside stdio. `src/docket/reads.py:1` ("Read-only task queries for the MCP read tools")
  is still accurate and is **not** touched.
- **No test pins the help line.** `tests/e2e/test_cli_mcp.py:29` asserts
  `(result.exit_code, result.stdout, result.stderr) == (0, "", "")` for `docket mcp serve`, and
  `tests/e2e/test_cli_install.py:155` checks only an exit code, for `install` and `uninstall`. The
  string `Serve the read tools` appears nowhere under `tests/`. Requirement 3 therefore arrives
  with a new given test rather than a re-pin.
- **The marker convention** is a module constant plus a decorator directly above the `def`:
  `MARK_4D = "Phase 4d given test: remove this marker"` with
  `@pytest.mark.xfail(reason=MARK_4D, strict=True)`. Phase 4d's constants are still in those files
  although its markers are gone, so leaving a spent constant behind is the house habit; delete the
  decorator line only.
- **Thirteen tools, sorted**: `acknowledge`, `cancel_task`, `change_deadline`, `claim_sends`,
  `complete_task`, `create_task`, `get_status`, `get_task`, `list_sends`, `list_tasks`,
  `plan_work_time`, `report_failed`, `snooze_task`. Today's `INSTRUCTIONS` names all thirteen, and
  the new text keeps that property (requirement 5).

## Owner's decisions

- **2026-12-28.** Conductor and the `langgraph` project are retired; Hermes is the only agent. The
  `langgraph` rows are gone from the roadmap's "Work in the other projects".
- **2026-12-28.** 4e is a small cleanup phase: reword `INSTRUCTIONS`, reword the `docket mcp serve`
  help and the server module's docstring, and update comments in tests only where this spec gives
  them. Removing stdio, changing behaviour and changing any tool are out of scope; the docs are
  another agent's work.
- **2026-12-28.** Prose names Hermes, and implies no other agent or client. **Identifiers and
  values do not move**: the `agent` audit actor, the `client="agent"` request-key string, Keychain
  item names, tool names and field names stay exactly as they are. The spec may say in prose that
  "the `agent` actor is Hermes".
- **2026-12-28.** The architect decides the wording and gives it verbatim here. The roadmap is not
  edited for 4e until the review passes.

## Architect's decisions

- **The approval clause moves to the front.** Today each write tool's sentence carries "once
  Conductor's step is approved". Rather than swap one name for another in that clause, the new text
  says once, at the top, that Hermes is the one agent calling these tools and relays what the owner
  approved, and the write sentence then reads "change tasks the owner has approved". One statement
  covers all nine write tools instead of five of them.
- **Every tool stays named in the instructions.** Requirement 5 makes that a test rather than a
  habit, and derives the list from the built server, so a later phase that adds a tool without
  mentioning it in the instructions fails rather than drifting.
- **The stdio help tells the truth about its client.** "no client uses it today" is a fact, not a
  deprecation: the transport stays, so the sentence says the tools are the same ones the HTTP
  listener serves.
- **The retired name is checked by a test as well as a search**, because searches run only when a
  verifier runs them and `scripts/check.py` runs on every phase from here on.
  `tests/unit/test_retired_names.py` scans `src/**/*.py` case-insensitively and names the file and
  line of any hit. The same file pins the server module's docstring, which is otherwise the one
  requirement with nothing but a search behind it; both tests read source as text, so a unit test
  never imports the MCP SDK (`tests/integration/test_import_direction.py:17`).
- **The two "Conductor's tool check" docstrings in `tests/integration/test_mcp_server.py` (`:1`,
  `:22`) are already reworded in the given files.** They are prose, they fail nothing, and so they
  cannot be a given test; the coder does not touch that file beyond removing one marker.

## Requirements

1. **`INSTRUCTIONS` is replaced verbatim.** In `src/docket/mcp_server/server.py`, the seven string
   literals of the `INSTRUCTIONS` assignment become these eight, with the `INSTRUCTIONS = (` and `)`
   lines unchanged:

   ```python
   INSTRUCTIONS = (
       "The owner's tasks in docket, and the reminders waiting to go out. Hermes is the one agent "
       "that calls these tools, and it relays what the owner approved. list_tasks, get_task, "
       "list_sends and get_status only read. create_task, complete_task, cancel_task, "
       "change_deadline and plan_work_time change tasks the owner has approved, and each takes a "
       "request_key: the same key with the same arguments changes nothing twice. snooze_task takes "
       "one too and only quiets a task's reminders until a time the owner asked for; it moves no "
       "deadline. claim_sends, acknowledge and report_failed deliver what the reminder loop queued; "
       "a send is acknowledged with its own retry key, never a request_key."
   )
   ```

   Copy it exactly, including each trailing space before a closing quote. The literals are indented
   by **four** spaces in the file; the three extra spaces above are this list's indentation. Three
   test files hold the same text and compare with `==`, so one wrong character fails three tests;
   the fastest check is to copy the literal block out of
   `tests/integration/test_mcp_snooze.py:20-27`, which is the same eight lines at the same indent.
2. **The server module's docstring is replaced verbatim.** `src/docket/mcp_server/server.py:1`
   becomes:

   ```python
   """The docket MCP server: the tools Hermes calls, over local HTTP or over stdio."""
   ```

   Deciding test:
   `tests/unit/test_retired_names.py::test_the_server_module_says_what_it_serves_and_to_whom`,
   which reads the file's first line as text rather than importing the module, so no unit test
   loads the MCP SDK.
3. **The `docket mcp serve` help line is replaced verbatim.** The docstring at
   `src/docket/cli.py:94` becomes:

   ```python
       """Serve the same tools as the HTTP listener over stdio; no client uses it today."""
   ```

   Typer takes that docstring as the command's help, so `.venv/bin/docket mcp serve --help` prints
   it, wrapped to the terminal width.
4. **No file under `src/` contains the retired name.** After requirements 1 to 3, `conductor`
   appears in no `.py` file under `src/` in any case. `tests/unit/test_retired_names.py::test_no_source_file_names_the_retired_client`
   is the deciding test; search 1 is the same check from outside pytest.
5. **The instructions name Hermes and every tool the server lists.** `INSTRUCTIONS` contains
   `Hermes`, contains no case of `conductor`, and contains the name of every tool `build_server`
   lists (thirteen today). Deciding test:
   `tests/integration/test_mcp_server.py::test_the_instructions_name_hermes_and_every_tool_the_server_lists`.
6. **Nothing but those three strings changes in `src/`.** No tool is added, removed or renamed; no
   tool description, input schema, output schema or annotation changes; no argument, default,
   setting, refusal code or audit actor changes; `client="agent"`, the `agent` actor and the
   Keychain item names stay. `git diff HEAD --numstat -- src` shows exactly two rows, `9\t8` for
   `src/docket/mcp_server/server.py` and `1\t1` for `src/docket/cli.py`.
7. **Both transports still serve the same thirteen tools.** `docket mcp serve` still calls
   `server.run("stdio")` and the HTTP listener of Phase 4a is untouched, so every earlier MCP test
   passes unchanged. The built server still carries `INSTRUCTIONS` through `build_server`
   (`src/docket/mcp_server/server.py:451`), not a copy.
8. **All seven given markers are removed, and nothing else under `tests/` changes.** Delete the
   seven `@pytest.mark.xfail(reason=MARK_4E, strict=True)` lines (in
   `tests/unit/test_retired_names.py` the reason is `MARK`, and that file has two), leaving the
   `MARK_4E` and `MARK` constants in place as Phase 4d left `MARK_4D`.
   `git diff HEAD --numstat -- tests` shows six rows: `0\t2` for `tests/unit/test_retired_names.py`
   and `0\t1` for each of the other five.
9. **The checks pass.** `.venv/bin/python scripts/check.py` ends with `All checks passed.`, at
   least 2364 passed, 0 failed, 0 skipped, 0 xfailed, no warnings summary, coverage `TOTAL ... 100%`
   with every critical module at 100%, and `ruff check` and `ruff format --check` clean. No
   dependency is added.

## Given files

Committed with this spec. Every test below is behind
`@pytest.mark.xfail(reason=MARK_4E, strict=True)` (in `tests/unit/test_retired_names.py` the
constant is `MARK`) and fails today, because today's `INSTRUCTIONS`, docstring and help line are the
old ones.

| Path | What it is | Tests |
| --- | --- | --- |
| `tests/integration/test_mcp_claims.py` | re-pin: the local `INSTRUCTIONS` literal is the new text; marker on `test_it_lists_the_thirteen_tools_with_the_three_send_tools` | 1 |
| `tests/integration/test_mcp_snooze.py` | re-pin: same literal, marker on `test_it_lists_the_thirteen_tools_with_snooze_task` | 1 |
| `tests/integration/test_mcp_edits.py` | re-pin: same literal, marker on `test_it_lists_the_two_edit_tools_with_the_write_hints` | 1 |
| `tests/integration/test_mcp_server.py` | new `test_the_instructions_name_hermes_and_every_tool_the_server_lists`, plus the `MARK_4E` constant and the two reworded docstrings (`:1`, `:22`) | 1 |
| `tests/unit/test_retired_names.py` | new file: `test_no_source_file_names_the_retired_client` scans `src/**/*.py` for `conductor`, case-insensitively, and `test_the_server_module_says_what_it_serves_and_to_whom` pins the first line of `server.py` | 2 |
| `tests/e2e/test_cli_mcp.py` | new `test_mcp_serve_help_says_the_stdio_transport_has_no_client`, plus the `MARK_4E` and `HELP` constants | 1 |

Given test count: **7**. Seven markers, all to be removed. The help test normalises the rendered help
(`result.stdout.replace("│", " ")`, then whitespace collapsed), so it holds whether Typer draws a
help panel or plain text, and whatever width it wraps at.

One thing to watch, because the architect reasoned it rather than ran it: if
`test_mcp_serve_help_says_the_stdio_transport_has_no_client` still fails **after** requirement 3 is
applied exactly, the cause is how the help is rendered, not your edit. Stop and report it; do not
edit the given test and do not reword the docstring to chase it. The repair is the architect's, and
is to assert on the command's docstring instead of its rendered help.

## Tests to write

None. The seven given tests are the acceptance criteria for requirements 1 to 5, and every earlier
MCP test is the acceptance criterion for requirements 6 and 7. If you believe a case is missing,
stop and report it rather than adding a test to a given file.

## Scope

| Path | Change |
| --- | --- |
| `src/docket/mcp_server/server.py` | requirement 1 (the seven literals of `INSTRUCTIONS` become eight) and requirement 2 (line 1). Nothing else, including `build_server` |
| `src/docket/cli.py` | requirement 3: the docstring at `:94`. Nothing else |
| `tests/integration/test_mcp_claims.py` | delete the `MARK_4E` decorator line |
| `tests/integration/test_mcp_snooze.py` | delete the `MARK_4E` decorator line |
| `tests/integration/test_mcp_edits.py` | delete the `MARK_4E` decorator line |
| `tests/integration/test_mcp_server.py` | delete the `MARK_4E` decorator line |
| `tests/unit/test_retired_names.py` | delete its two `MARK` decorator lines |
| `tests/e2e/test_cli_mcp.py` | delete the `MARK_4E` decorator line |
| `docs/progress.md` | one `## Phase 4e:` entry, in the form of `docs/phase-conventions.md` |

No other file. If you think one is needed, stop and report it.

## Out of scope

- Removing or deprecating the stdio transport, or changing `server.run("stdio")`.
- Any behaviour change: a tool added, removed or renamed; a description, schema, annotation,
  argument, default, setting, refusal code or message changed; anything about the HTTP listener,
  the token guard, the loop, the store or a migration.
- Renaming identifiers or values. `client="agent"`, the `agent` audit actor, Keychain item names,
  tool names and field names stay. Hermes is prose.
- `src/docket/reads.py:1` ("Read-only task queries for the MCP read tools"), which is accurate.
- Every file under `docs/`, including `docs/architecture.md`, `docs/handoffs/langgraph.md` and
  `docs/roadmap.md`. Another agent owns the docs; the roadmap is updated for 4e only after the
  review passes.
- Rewording any test prose other than the two docstrings already in the given files.

## Rules that bite

- **The three re-pinned copies are byte-for-byte.** They are compared with `==`, so a missing
  trailing space inside a literal, a straight-to-curly apostrophe or a rewrapped segment fails
  `test_mcp_claims.py`, `test_mcp_snooze.py` and `test_mcp_edits.py` at once. Copy requirement 1,
  do not retype it.
- **`ruff format` must leave your literals alone.** Each line of requirement 1 is under the
  project's 100-character limit with its four-space indent and quotes; do not re-split or join the
  segments, and run `ruff format --check .` before you report.
- **Do not rename anything.** The temptation in a phase like this is to rename `client="agent"` to
  `"hermes"`. That would change a persisted value and break the request-key table; the owner has
  ruled it out. Search 8 fails if `hermes` appears in `src/docket/core.py`.
- **Leave spent `MARK_4E` constants in place.** Deleting them is an unlisted change and moves the
  numstat of requirement 8.
- **No new dependency, no new setting, no migration.** The schema stays at 8.
- **Nothing here reads a real account, a real Keychain or the network.** `--help` and `build_server`
  touch neither; the test suite blocks anything but 127.0.0.1.

## Acceptance

| Command | Must show |
| --- | --- |
| `.venv/bin/python -m pytest --no-cov -q` | at least `2364 passed`, 0 failed, 0 skipped, 0 xfailed |
| `.venv/bin/python scripts/check.py --first core` | last line `All checks passed.`; `tests (core): passed`; at least 2364 passed (N 2360 + 4 new given tests), 0 failed, 0 skipped, 0 xfailed; no warnings summary; every line of the `Sections:` table shows 0 failed |
| `.venv/bin/python -m pytest tests/unit/test_retired_names.py "tests/integration/test_mcp_server.py::test_the_instructions_name_hermes_and_every_tool_the_server_lists" "tests/integration/test_mcp_claims.py::test_it_lists_the_thirteen_tools_with_the_three_send_tools" "tests/integration/test_mcp_snooze.py::test_it_lists_the_thirteen_tools_with_snooze_task" "tests/integration/test_mcp_edits.py::test_it_lists_the_two_edit_tools_with_the_write_hints" "tests/e2e/test_cli_mcp.py::test_mcp_serve_help_says_the_stdio_transport_has_no_client" --no-cov -q` | `7 passed` |
| `.venv/bin/python -m coverage report --show-missing` | `TOTAL` at `100%`, 0 missing and 0 partial branches |
| `.venv/bin/docket mcp serve --help` | exit 0, and the help contains `Serve the same tools as the HTTP listener over stdio; no client uses it today.` (possibly wrapped), with no `Conductor` |
| `git diff HEAD --numstat -- src` | exactly two rows: `src/docket/mcp_server/server.py` at **either `8\t7` or `9\t8`** (see Corrections item 1: a verbatim copy of requirement 1 leaves one literal unchanged, so git sees `8\t7`; a different split gives `9\t8`) and `1\t1  src/docket/cli.py`. The gate's intent is the value of `INSTRUCTIONS`, which the three given tests pin with `==`; read both diffs and confirm nothing but the literals and the two docstrings moved |
| `git diff HEAD --numstat -- tests` | six rows: `0\t4` for `tests/unit/test_retired_names.py` (two `xfail` decorators, the stranded `import pytest` and its blank line, see Corrections item 1) and `0\t1` for each of the other five given files; read the diffs and confirm every deletion is an `xfail` decorator line or that forced import |
| `.venv/bin/python docs/verification/probe-04e.py` | last line `FAILURES 0` |
| `.venv/bin/python -m ruff format --check .` | `... files already formatted`, nothing to reformat |
| `.venv/bin/python scripts/check_reports.py --phase 4e` | `Reports OK.` |
| `.venv/bin/python -m pip list \| wc -l` | the same number as before the phase (no dependency added) |

Searches. Each must print nothing.

```zsh
git grep --untracked -n -i conductor -- src
git grep --untracked -n -F "Conductor's tool check" -- tests
git grep --untracked -n -F 'read tools over stdio' -- src
git grep --untracked -n -F 'Serve the read tools' -- src
git grep --untracked -n -E 'langgraph|LangGraph' -- src
git grep --untracked -n -E 'Discord|discord' -- src
git grep --untracked -n -F 'xfail' -- tests
git grep --untracked -n -i hermes -- src/docket/core.py
```

Search 1 is requirement 4 from outside pytest. Search 2 is the stale test prose the given files
already fixed (`tests/integration/test_mcp_server.py:1` and `:22`), and it is deliberately the exact
phrase rather than the bare name: `tests/` legitimately contains `conductor` as a synthetic
**invalid** client value (`tests/integration/test_core_state_keys.py:139` and `:160`,
`test_core_value_types.py:123` and `:148`, `test_core_edit_keys.py:158`), and the given tests of
requirements 4 and 5 must name the retired word to forbid it. A bare `-i conductor -- tests` could
therefore never print nothing, and is not run. Searches 3 and 4 are the two old strings of
requirements 2 and 3, so they fail if a docstring was half-edited. Search 5 keeps the retired
project's name out of the code; it covers `src` only, for the same reason as search 2, since
`tests/unit/test_retired_names.py:3` names the project in its docstring. Search 6 is the standing
rule from Phase 4b: the app has no outbound path to a chat service. Search 7 is requirement 8: every
marker in the repository is gone. Search 8 is the no-renaming rule, on the module where the client
strings and the audit actor live; `client.hermes` is a Keychain item name elsewhere in `src/`, which
is why this search names one file rather than the tree (it prints nothing today, and must still
print nothing after).

## Corrections

1. **2026-12-28, two numstat gates were fragile (architect's defect, found by the verifier).** Both
   were in the gates only; no requirement changed, and the phase passed with 2,364 tests and no
   findings.

   - **`src/docket/mcp_server/server.py` at `9\t8`.** Requirement 1's third new literal,
     `"list_sends and get_status only read. create_task, complete_task, cancel_task, "`, is
     byte-identical to the old second literal and sits at the same place in the block, so a
     verbatim, line-for-line copy leaves it as context and git reports **`8\t7`**. Reaching `9\t8`
     means resplitting a word boundary for no reason but the diff tool. The gate now accepts
     **either** value. What matters is the value of `INSTRUCTIONS`, and that is already pinned
     byte-for-byte by the `==` comparison in the three given tests, not by a line count.
   - **`tests/unit/test_retired_names.py` at `0\t2`.** Deleting both `@pytest.mark.xfail`
     decorators leaves `import pytest` with no user, which `ruff check` fails as F401. The honest
     diff is **`0\t4`**: the two decorators, the stranded import and its blank line. The Scope row
     "delete its two `MARK` decorator lines" is read as including whatever that deletion strands.

   **Requirements 6 and 8 keep their wording**, which is what the phase had to deliver; where their
   numbers differ from the gates above, the gates rule. The guide's G6 and G7 and its "Reasonable
   variations" carry the same two allowances.

   **What to re-run:** nothing. Both values were observed in the passing run
   (`docs/reviews/phase-04e-hermes-wording.md:47-48`), and this correction records them rather than
   asking for new work.
