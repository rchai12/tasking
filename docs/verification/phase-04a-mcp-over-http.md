# Verification guide: Phase 4a (MCP over local HTTP)

Spec: `docs/phases/phase-04a-mcp-over-http.md`. Follow `docs/phase-conventions.md` ("For the verifier"). Never connect to Google, Microsoft Graph, Discord, Hermes, the email service or Conductor, never read the Keychain, and never open the real data folder. Nothing here starts a real Hermes: the probe and the given tests are both ends of the conversation.

## 1. Coder ran

Stop with FAIL ("the coder did not run") if any of these is missing:

- `grep -c "^## Phase 4a: " docs/progress.md` prints `1`

Stop with FAIL ("the coder stopped") if that entry's first `Follow-ups` line starts with `Stopped:`, as "A stopped coder" in `docs/phase-conventions.md` says. With no entry, `git status --short` tells "the coder did not run" (no Scope path changed) from "the coder broke off without reporting" (Scope paths changed; name them under `For the architect`).

Stop with FAIL ("the baseline is not committed") if `git ls-files --error-unmatch docs/phases/phase-04a-mcp-over-http.md tests/unit/test_settings_mcp_port.py tests/unit/test_clients_hermes.py tests/integration/test_mcp_http.py tests/integration/test_service_mcp.py tests/e2e/test_cli_run_mcp.py docs/verification/probe-04a.py` fails: the diff gates can only be judged against a committed spec and given files. If the coder's work is already committed (a commit after the spec's, and a clean tree), judge every `git diff HEAD` gate against the spec's commit instead (`git log --diff-filter=A --format=%h -1 -- docs/phases/phase-04a-mcp-over-http.md`), and the `git status --short` gate with `git diff <that commit> --name-status`.

## 2. Gates

Run each from the repository root, in this order: `.venv/bin/python scripts/accept.py --phase 4a --guide` runs them and the searches, one line each. Given test count: 57 (56 before the spec's Corrections section added the statelessness test).

| # | Command | Must show |
|---|---|---|
| G1 | `.venv/bin/python -m pytest --no-cov -q --ignore=tests/unit/test_settings_mcp_port.py --ignore=tests/unit/test_clients_hermes.py --ignore=tests/integration/test_mcp_http.py --ignore=tests/integration/test_service_mcp.py --ignore=tests/e2e/test_cli_run_mcp.py` | at least 2172 passed, 0 failed, 0 xfailed (the markers are gone, so the 13 re-pinned tests pass again; a `*_more.py` file adds to the count) |
| G2 | `.venv/bin/python scripts/check.py --first core` | last line `All checks passed.`; summary lists `tests (core): passed`; at least 2229 passed, 0 failed, 0 skipped, 0 xfailed; no warnings summary; every line of the `Sections:` table shows 0 failed |
| G3 | `.venv/bin/python -m pytest tests/unit/test_settings_mcp_port.py tests/unit/test_clients_hermes.py tests/integration/test_mcp_http.py tests/integration/test_service_mcp.py tests/e2e/test_cli_run_mcp.py --no-cov -q` | `57 passed` |
| G4 | `.venv/bin/python -m coverage report --include=src/docket/mcp_http.py,src/docket/service.py,src/docket/clients.py,src/docket/config.py,src/docket/domain.py,src/docket/launchd.py --fail-under=100`, right after `check.py` | exit 0, `TOTAL` at `100%` |
| G5 | `.venv/bin/python docs/verification/probe-04a.py` | every line ends in `ok`; last line `FAILURES 0` |
| G6 | `grep -c "^## Phase 4a: " docs/progress.md` | `1` |
| G7 | `.venv/bin/python scripts/check_reports.py --phase 4a` | `Reports OK.` |
| G8 | `.venv/bin/python -m pip list --format=freeze \| wc -l` | the same count as before this phase (`52` when Phase 5g measured it); a higher count means a package was added, which is a finding |
| G9 | `git diff HEAD --stat -- docs/verification/probe-04a.py tests/fakes.py tests/support.py tests/conftest.py tests/sections.toml tests/mcp_cases.py tests/notifier_cases.py docs/reviews AGENTS.md pyproject.toml scripts/check.py src/docket/mcp_server/server.py src/docket/server.py src/docket/web.py src/docket/reminders.py src/docket/pruning.py src/docket/store.py src/docket/schema.py src/docket/views.py src/docket/problems.py` | no output |
| G10 | `git diff HEAD --numstat -- tests/unit/test_settings_mcp_port.py tests/unit/test_clients_hermes.py tests/integration/test_mcp_http.py tests/integration/test_service_mcp.py tests/e2e/test_cli_run_mcp.py` | `0	4`, `0	5`, `32	9`, `0	6`, `0	4` for those files (the markers, plus the 32 lines the spec's Corrections section added to `test_mcp_http.py`) |
| G11 | `git diff HEAD --numstat -- tests/unit/test_clients.py tests/unit/test_launchd_plan.py tests/integration/test_closed_lists.py tests/integration/test_domain_schema.py tests/integration/test_service.py tests/integration/test_service_prune.py tests/integration/test_web_identity.py tests/e2e/test_cli_clients.py tests/e2e/test_cli_install.py tests/e2e/test_cli_run.py` | `0	1` for each of the ten re-pinned files, except `0	2	tests/integration/test_service.py` |
| G12 | `git status --short` | only the Scope paths |

(In G8, `\|` is a `|` in the command.)

## 3. Spot checks

For a module under `src/`, write the change as an exact old and new text in the module the coder wrote and run `.venv/bin/python scripts/spot_check.py <module> --old '<old>' --new '<new>' --test '<deciding test>' --row S<n>`; it restores the module and prints one line. For any other file:
1. Copy the module outside the repository.
2. Make the change described in the module the coder wrote.
3. Run the deciding test with `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m pytest '<test>' --no-cov -q --tb=line`, and confirm it fails with the "Broken" value; rerun with `-vv` only when it doesn't.
4. Restore the module from your copy, delete `src/docket/__pycache__`, and confirm `git diff` is as before.

A different failure from the "Broken" column is a note, not a finding; a pass is a finding.

| # | Module | Change | Deciding test | Correct | Broken |
|---|---|---|---|---|---|
| S1 | `mcp_http.py`, the guard | answer the lifespan scope instead of passing it on (send `lifespan.startup.complete`) | `tests/integration/test_mcp_http.py::test_the_guard_forwards_the_lifespan_scope_so_the_session_manager_starts` | the inner app saw `lifespan` | `AssertionError: the guard answered the lifespan itself: ...` |
| S2 | `mcp_http.py`, the token check | compare with `==` on the decoded header instead of `hmac.compare_digest` on bytes | `tests/integration/test_mcp_http.py::test_the_guard_refuses_a_missing_or_wrong_token[not-ascii]` | 401 | a `UnicodeDecodeError` or `TypeError` instead of 401 |
| S3 | `mcp_http.py`, the host check | allow any host (drop the check) | `tests/integration/test_mcp_http.py::test_the_guard_refuses_another_host_before_it_looks_at_the_token[elsewhere]` | 400 `wrong_host` | `assert 204 == 400` |
| S4 | `mcp_http.py`, the 401 | leave out the `WWW-Authenticate` header | `tests/integration/test_mcp_http.py::test_the_guard_refuses_a_missing_or_wrong_token[absent]` | the header is `Bearer` | `KeyError: 'www-authenticate'` |
| S5 | `mcp_http.py`, `build_mcp_app` | pass `stateless_http=False` | `tests/integration/test_mcp_http.py::test_a_call_carries_no_session_because_the_listener_is_stateless` | `(200, False)` | `assert (200, True) == (200, False)`: a stateful listener mints a session for a request that carries none and answers with an `Mcp-Session-Id`. If it instead refuses the un-initialized opening request, the status differs too (for example `assert (400, False) == (200, False)`); either way the row fails |
| S6 | `mcp_http.py`, `make_listener` | configure `lifespan="off"` | `tests/integration/test_mcp_http.py::test_the_listener_binds_only_this_machine_and_runs_the_lifespan` | `lifespan == "on"` | `assert 'off' == 'on'` |
| S7 | `service.py`, the MCP line | say `NO_MCP_LINE` even when a token exists | `tests/integration/test_service_mcp.py::test_with_a_hermes_token_the_listener_runs_beside_the_api` | the `MCP on ...` line | `assert [...'MCP is not served...'] == [...'MCP on http://127.0.0.1:8768/mcp'...]` |
| S8 | `service.py`, the way out | never set the listener's `should_exit` | `tests/integration/test_service_mcp.py::test_the_listener_is_stopped_and_joined_when_the_server_returns` | the listener stopped | the test hangs on the join, or `assert [False] == [True]` |
| S9 | `service.py`, the checks | build the MCP app in the listener thread instead of the main thread | `tests/integration/test_service_mcp.py::test_the_mcp_app_is_built_on_the_main_thread_before_a_line_is_said` | built on `MainThread` | `assert ['docket-mcp'] == ['MainThread']` |
| S10 | `clients.py`, `client_tokens` | iterate `CLIENTS` instead of `domain.API_CLIENTS` | `tests/unit/test_clients_hermes.py::test_the_intake_api_never_accepts_the_hermes_token` | `{}` until an email token exists | `assert {'...': 'hermes'} == {}` |
| S11 | `config.py`, `_FIELD_MESSAGES` | put the MCP port's entry before the web port's | `tests/unit/test_settings_mcp_port.py::test_a_bad_web_port_is_named_before_a_bad_mcp_port` | `DOCKET_WEB_PORT must be 1024 to 65535` | `assert 'DOCKET_MCP_PORT...' == 'DOCKET_WEB_PORT...'` |
| S12 | `launchd.py`, `plan` | leave out the `DOCKET_MCP_PORT` key | `tests/unit/test_launchd_plan.py::test_the_plan_holds_the_program_the_settings_and_nothing_else` | six environment keys | `assert {...5 keys...} == {...6 keys...}` |

## 4. Probe

Run `.venv/bin/python docs/verification/probe-04a.py` from the repository root. It is a given file: do not edit it. Every line must end in `ok`; the last line must be `FAILURES 0`. A stop at the probe's own `assert` lines, before its self-check prints `ok`, is the probe's fault: report it under "For the architect", not as a finding. It touches no network beyond 127.0.0.1, no Keychain and no real data folder.

The probe starts `docket run` as a real child process with real uvicorn, a throwaway `HOME` and data folder and an in-memory keychain, on two free ports. With a Hermes token it requires: the three lines on stdout; the MCP endpoint refusing a request with no token, with a wrong token and with the **email** token, each 401 `{"error":"unauthorized"}` with `WWW-Authenticate: Bearer` and no trace of any token in the answer; a foreign `Host` header refused 400 `{"error":"wrong_host"}`; an authorized `initialize` answered 200 by the docket server; the intake API still answering 201 then 200 for one repeated task on its own port, and refusing the Hermes token 401; and a clean SIGTERM with exit 0 and an empty stderr. Without a Hermes token it requires the `MCP is not served` line, nothing listening on the MCP port, and intake still served.

## 5. Searches

Each prints nothing. A match is a finding against the rule it names.

| # | Rule | Command |
|---|---|---|
| Q1 | no network code outside the listeners | `git grep --untracked -n -E 'import (socket\|ssl\|http\|urllib\|requests\|httpx)([^A-Za-z_]\|$)\|from (socket\|ssl\|http\|urllib\|requests\|httpx)([^A-Za-z_]\|$)' -- src` |
| Q2 | no output outside the CLI | `git grep --untracked -n -E 'print\(\|logging\|logger\|warnings\.warn' -- src ':!src/docket/cli.py'` |
| Q3 | time read only in clock.py, through the module | `git grep --untracked -n -E 'datetime\.now\|datetime\.utcnow\|date\.today\|time\.time\(\|from docket\.(clock\|ids) import' -- src ':!src/docket/clock.py'` |
| Q4 | no coverage or lint exclusions in this phase's modules | `git grep --untracked -n -E 'pragma: no cover\|noqa' -- src/docket/mcp_http.py src/docket/service.py src/docket/clients.py src/docket/config.py src/docket/domain.py src/docket/launchd.py` |
| Q5 | no OAuth, no SDK auth provider, no JSON-response mode | `git grep --untracked -n -E 'AuthSettings\|TokenVerifier\|BearerAuthBackend\|auth_server_provider\|json_response=True\|issuer_url' -- src` |
| Q6 | the listener binds no other address | `git grep --untracked -n -E '0\.0\.0\.0\|\[::\]' -- src/docket/mcp_http.py` |
| Q7 | the token is never compared loosely or formatted into text | `git grep --untracked -n -E 'token ==\|== token\|token!=\|!= token\|str\(token\)\|f".*token' -- src/docket/mcp_http.py` |
| Q8 | no daemon thread, no thread hook and no join timeout in the service | `git grep --untracked -n -E 'daemon\|excepthook\|\.join\([^)]' -- src/docket/service.py` |
| Q9 | no docket import inside a function (Phase 5c's rule) | `git grep --untracked -n -E '^[[:space:]]+(from\|import) docket' -- src/docket/mcp_http.py src/docket/service.py` |
| Q10 | the session settings stay at this phase's choice | `git grep --untracked -n -E 'stateless_http=False\|session_idle_timeout\|max_sessions\|event_store' -- src` |

(In the table, `\|` is a `|` in the command.)

## 6. Reasonable variations

These are correct even though the spec does not spell them out:

- Writing the guard as a nested `async def`, a small class with `__call__`, or `functools.partial`, as long as a non-`http` scope reaches the inner app untouched.
- Sending the refusal with or without a `Content-Length` header, and in one or two `http.response.body` messages.
- Reading the `host` and `authorization` headers by scanning `scope["headers"]` in any shape, including a small private helper, as long as the comparison stays on bytes.
- Keeping the two allowed hosts as a `set`, a `tuple` or a `frozenset`, built once per app or per request.
- Naming the private helpers anything; adding `__all__`; ordering the new `EnvironmentVariables` key anywhere in the dict (equality ignores order).
- Deriving `UNKNOWN_CLIENT_MESSAGE` with `", ".join(CLIENTS)` or an equivalent, as long as its value is exactly `Clients are: email, hermes.`
- Extra behaviour tests in `tests/integration/test_mcp_http_more.py`.

## 7. Verdict

Write `docs/reviews/phase-04a-mcp-over-http.md` in the form `docs/phase-conventions.md` gives (`# Review: Phase 4a`), then run `.venv/bin/python scripts/check_reports.py --phase 4a`; it must print `Reports OK.`
