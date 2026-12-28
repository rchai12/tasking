# Verifying Phase 4e: Hermes in the server's own words

Spec: `docs/phases/phase-04e-hermes-wording.md`. Read it first; this guide only says how to check
it. Phase 4e changes three strings and no behaviour, so the gates are mostly about what did **not**
move: thirteen tools, every schema, every hint, every identifier, every persisted value.

N = 2360, the total of Phase 4d's review (`docs/reviews/phase-04d-snooze-reminders.md:4`). Given
test count: 7 (three existing tests re-pinned to the new `INSTRUCTIONS` text, four new), none of
which adds a parametrize case. The Start line is therefore `2357 passed, 7 xfailed` and the finished
phase must reach at least 2364 passed with 0 xfailed.

## 1. Coder ran

From `docs/progress.md`'s `## Phase 4e:` entry, confirm the coder reported: the Start line
(`2357 passed, 7 xfailed`), `scripts/check.py` ending `All checks passed.`, and which files were
changed. Two files under `src/` and six under `tests/` is the whole phase; `docs/progress.md` is the
seventh. Anything else is a finding unless the entry explains it as a deviation and you agree with
it.

## 2. Gates

Run each from the repository root. G1 to G11 are the spec's Acceptance rows in order.

| # | Command | Must show |
| --- | --- | --- |
| G1 | `.venv/bin/python -m pytest --no-cov -q` | at least `2364 passed`, 0 failed, 0 skipped, 0 xfailed (all seven markers are gone, so the three re-pinned tests and the four new ones pass) |
| G2 | `.venv/bin/python scripts/check.py --first core` | last line `All checks passed.`; summary lists `tests (core): passed`; at least 2364 passed (N 2360 + 4 new given tests), 0 failed, 0 skipped, 0 xfailed; no warnings summary; every line of the `Sections:` table shows 0 failed |
| G3 | the spec's node-id command (the seven given tests by id, `--no-cov -q`) | `7 passed` |
| G4 | `.venv/bin/python -m coverage report --show-missing` | `TOTAL` at `100%`, 0 missing, 0 partial branches, every critical module at 100% |
| G5 | `.venv/bin/docket mcp serve --help` | exit 0; the help contains `Serve the same tools as the HTTP listener over stdio; no client uses it today.`, possibly wrapped across lines; no `Conductor` |
| G6 | `git diff HEAD --numstat -- src` | exactly two rows: `src/docket/mcp_server/server.py` at **`8\t7` or `9\t8`**, and `1\t1  src/docket/cli.py`. A verbatim copy of requirement 1 leaves its third literal unchanged at the same position, so git reports `8\t7`; a different split reports `9\t8`. Both pass. Read both diffs: the deletions are the old `INSTRUCTIONS` literals plus line 1, the insertions the new literals plus line 1, and the CLI's single line is the docstring at `:94` |
| G7 | `git diff HEAD --numstat -- tests` | six rows: `0\t4` for `tests/unit/test_retired_names.py`, `0\t1` for each of the other five. Every deletion must be an `@pytest.mark.xfail(...)` line, except that `test_retired_names.py` also loses `import pytest` and its blank line: with both decorators gone the import has no user and `ruff check` fails it as F401. A coder-written test, a deleted `MARK` constant or an edited literal in these files is a finding |
| G8 | `.venv/bin/python docs/verification/probe-04e.py` | three `ok` lines, last line `FAILURES 0` |
| G9 | `.venv/bin/python -m ruff format --check .` | nothing to reformat |
| G10 | `.venv/bin/python scripts/check_reports.py --phase 4e` | `Reports OK.` |
| G11 | `.venv/bin/python -m pip list \| wc -l` | the same number as before the phase; no dependency was added |

G5 and the help test behind it were reasoned from Typer's rendering, not run, when the spec was
written: if the coder's progress entry says the help test failed after requirement 3 was applied
verbatim, that is an architect's defect to repair (assert on the command's docstring instead), not a
coder finding.

G6 and G7 carry the spec's 2026-12-28 correction (its `## Corrections`, item 1): as first written
they demanded `9\t8` and `0\t2`, which a verbatim copy of requirement 1 and a clean `ruff check`
respectively cannot produce. Requirements 6 and 8 did not change; the two gates did.

G6 is the gate that carries requirement 6. If the server file shows more than nine insertions, read
every added line: a tool description, an annotation or a schema touched here is a behaviour change
and a finding, however harmless it looks.

## 3. Spot checks

Each row is a one-line mutation of the finished code; apply it, run the deciding test, see the
"Broken" value, then revert. Every mutation here must make its test fail; a surviving mutation is a
finding against this guide, not against the coder.

| # | Module | Change | Deciding test | Correct | Broken |
| --- | --- | --- | --- | --- | --- |
| S1 | `server.py` | in the first literal of `INSTRUCTIONS`, `Hermes is the one agent ` → `This is the one agent ` | `test_the_instructions_name_hermes_and_every_tool_the_server_lists`, and the three `==` tests | `"Hermes" in text` | `assert "Hermes" in text` fails; the three copies also stop matching |
| S2 | `server.py` | drop the trailing space inside one literal, say `...and each takes a ` → `...and each takes a` | `test_it_lists_the_thirteen_tools_with_snooze_task` (and the other two copies) | `server().instructions == INSTRUCTIONS` | the two strings differ by one space and the comparison fails |
| S3 | `server.py` | delete one tool name from the instructions: `list_sends and get_status only read.` → `get_status only reads.` | `test_the_instructions_name_hermes_and_every_tool_the_server_lists` | `[name for name in sorted(tools()) if name not in text] == []` | `['list_sends']`, so requirement 5's "every tool" half bites |
| S4 | `server.py` | restore the Phase 6a docstring on line 1 (`"""The docket MCP server: read tools over stdio."""`) | `test_the_server_module_says_what_it_serves_and_to_whom` | the first line equals the new docstring | the first line is the old one and the comparison fails; the probe's third check and search 3 also fire |
| S5 | `cli.py` | restore `"""Serve the read tools to Conductor over stdio."""` | `test_mcp_serve_help_says_the_stdio_transport_has_no_client` | the help contains the new sentence and no `conductor` | both assertions fail, and `tests/unit/test_retired_names.py::test_no_source_file_names_the_retired_client` reports `src/docket/cli.py:94` |
| S6 | `cli.py` | keep the new sentence but change one word: `no client uses it today.` → `no client uses it yet.` | `test_mcp_serve_help_says_the_stdio_transport_has_no_client` | `HELP in shown` | the retired-name assertion still passes, but `HELP in shown` fails, so the test pins the text and not merely the absence of a name |
| S7 | `server.py` | pass a copy rather than the constant in `build_server`: `instructions=INSTRUCTIONS` → `instructions=INSTRUCTIONS + " "` | the three `==` tests, and `test_the_server_is_named_and_logs_nothing_below_critical` | the built server carries the module's own text | all four fail, and the probe's second check reports a copy |

S4 and S5 are the two halves of "the retired name is gone": one is prose nobody renders, the other
is the line the owner sees in a terminal. S2 exists because three test files compare the text with
`==`, and a lost trailing space is the likeliest way to break that; it is also the mutation most
likely to be mistaken for a passing phase if only the new-text tests are run.

## 4. Probe

`.venv/bin/python docs/verification/probe-04e.py`, run from the repository root, must print three
`ok` lines and end with `FAILURES 0`.

It is deliberately small, because 4e has no behaviour to probe. What it adds over the test suite is
that it reads the three strings from **outside** pytest: it runs the installed `.venv/bin/docket`
as a real process and reads the rendered help; it builds the real MCP server in a child process over
a temporary data folder and reads the `instructions` the SDK will hand to a client, checking that
the built server carries the module's own constant rather than a copy, that Hermes is named and that
all thirteen tool names appear; and it scans `src/**/*.py` for the retired name itself. Every child
runs with every `DOCKET_` variable stripped and a temporary `DOCKET_DATA_DIR`, with an in-memory
keychain installed before any `docket` import, so no real data folder, Keychain or network is
touched.

If the probe cannot find `.venv/bin/docket` it says so and fails; that is an environment problem,
not a phase finding.

## 5. Searches

Each must print nothing. They are the spec's "Searches" block, Q1 to Q8 in that order.

| # | What it proves | Command |
| --- | --- | --- |
| Q1 | the retired client is named nowhere in the package | `git grep --untracked -n -i conductor -- src` |
| Q2 | the stale test prose is gone | `git grep --untracked -n -F "Conductor's tool check" -- tests` |
| Q3 | the server module's docstring was fully replaced | `git grep --untracked -n -F 'read tools over stdio' -- src` |
| Q4 | the CLI help line was fully replaced | `git grep --untracked -n -F 'Serve the read tools' -- src` |
| Q5 | the retired project's name is not in the code | `git grep --untracked -n -E 'langgraph\|LangGraph' -- src` |
| Q6 | no chat-service text survives | `git grep --untracked -n -E 'Discord\|discord' -- src` |
| Q7 | every given marker is gone | `git grep --untracked -n -F 'xfail' -- tests` |
| Q8 | nothing was renamed to the agent's name | `git grep --untracked -n -i hermes -- src/docket/core.py` |

Two of these are narrower than they first look, on purpose. **Q2 is the exact phrase, not the bare
name**: `tests/` legitimately uses `conductor` as a synthetic invalid client value
(`tests/integration/test_core_state_keys.py:139`, `:160`, `test_core_value_types.py:123`, `:148`,
`test_core_edit_keys.py:158`), and the given tests of requirements 4 and 5 must name the retired
word in order to forbid it, so a bare `-i conductor -- tests` could never print nothing. **Q5 covers
`src` only**, because `tests/unit/test_retired_names.py:3` names the project in its docstring. Do
not widen either one; a search that contradicts a requirement is the defect Phase 4d's Corrections
item 1 records. **Q8 prints nothing today as well**, and is a standing guard rather than a sign of
progress: it fails if anyone renames `client="agent"` or the `agent` audit actor, which the owner
ruled out.

## 6. Reasonable variations

Accept these; they are not findings.

- Splitting the new `INSTRUCTIONS` into different segments, or at different words, as long as the
  concatenated string is byte-identical to requirement 1 and `ruff format --check` passes. The three
  copies compare the whole string, not the lines. This is also why G6 takes two values: a verbatim
  copy gives `8\t7` and a resplit gives `9\t8`, and neither says anything about correctness.
- Removing `import pytest` from `tests/unit/test_retired_names.py` along with its two decorators.
  It is not optional: with both markers gone the import has no user and `ruff check` fails it as
  F401, which is why G7 expects `0\t4` for that file. Removing anything else from it is a finding.
- Keeping or deleting the now-spent `MARK_4E` and `MARK` constants in the six given files. The spec
  asks for them to stay (so requirement 8's numstat holds), but a deleted constant with a matching
  numstat row and a passing suite is cosmetic; say so in the review rather than failing the phase.
- Reflowing the `INSTRUCTIONS = (` assignment's parentheses if `ruff format` prefers it.
- Wording of the `docs/progress.md` entry, as long as it has the Start line, the final counts and
  the changed files.

Not acceptable, however the suite looks: any renamed identifier or persisted value, any tool or
schema change, removing the stdio transport, a new dependency, or an edit to a file outside the
spec's Scope table (including anything under `docs/` other than `docs/progress.md`).

## 7. Verdict

PASS requires: G1 to G11 as written, all seven spot checks biting, the probe at `FAILURES 0`, all
eight searches silent, and the diff confined to the Scope table. Record the passed count from G2 in
the review's head, one row per requirement AC-1 to AC-9 with `file:line` evidence, and note that the
roadmap is still to be updated for 4e once this review passes (the spec forbids the coder to touch
it).
