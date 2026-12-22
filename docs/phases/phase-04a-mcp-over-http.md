# Phase 4a: MCP over local HTTP

## Goal

Serve the existing MCP tools over local HTTP on 127.0.0.1, authenticated with a Keychain token, so that Hermes (an agent on this Mac that sends the messages through Discord) can call the app. The stdio server for Conductor is untouched: `docket mcp serve` keeps its transport and its tools. `docket run` gains a second listener, in its own thread on `DOCKET_MCP_PORT`, built from the same `build_server(settings)` definition and wrapped in a token guard that refuses anything without the Hermes token. The outbox tools, the loop without a notifier and the problems and status tool are 4b; `snooze_task` is 4c.

Sections: `core`. The `tooling` section runs in the full check.

Follow `docs/phase-conventions.md`. N is 2172, the tests the previous phase (5j) left passing.

Start: `.venv/bin/python -m pytest --no-cov -q --ignore=tests/unit/test_settings_mcp_port.py --ignore=tests/unit/test_clients_hermes.py --ignore=tests/integration/test_mcp_http.py --ignore=tests/integration/test_service_mcp.py --ignore=tests/e2e/test_cli_run_mcp.py` must show `2159 passed, 13 xfailed`. The five ignored files are this phase's new given test files; they cannot import until `mcp_http`, `config.mcp_port` and `clients.mcp_token` exist. The 13 xfailed are the re-pinned tests of earlier phases listed under "Given files".

## Facts

- The MCP server is `mcp.server.mcpserver.MCPServer`, built once by `mcp_server.server.build_server(settings)` (`src/docket/mcp_server/server.py:154`), which checks the home zone, opens and closes one store (`:155-156`), registers **seven** tools (`:227-241`: `list_tasks`, `get_task`, `create_task`, `complete_task`, `cancel_task`, `change_deadline`, `plan_work_time`) and is run by `serve(server)` as `server.run("stdio")` (`:245-246`). There are seven tools, not eight.
- The installed SDK is `mcp` 2.3.0 and already ships the HTTP transport. `MCPServer.streamable_http_app` (`mcp/server/mcpserver/server.py:1288-1301`) takes keyword-only `streamable_http_path="/mcp"`, `json_response=False`, `stateless_http=False`, `host="127.0.0.1"` and others, and returns a `Starlette` app built with `lifespan=lambda app: session_manager.run()` (`mcp/server/lowlevel/server.py:847-852`). **It has no `middleware=` parameter**, so a token check has to wrap the app it returns.
- `StreamableHTTPSessionManager.run()` must be driven by the app's lifespan ("Use this in the lifespan context manager of your Starlette app", `mcp/server/streamable_http_manager.py:140-145`) and may be entered only once (`:136-138`, `:149-153`). With `stateless_http=True` each request gets a fresh transport with `mcp_session_id=None` (`:200-213`), so the caller carries no `Mcp-Session-Id`; stateful mode instead expires sessions after 1800 s and caps them at 10,000 (`:38,41`) and answers 404 `Session not found` for an unknown id (`:279,306`).
- Sync tool functions are already run off the event loop: `Tool.run` goes through `FuncMetadata.call_fn`, which does `await anyio.to_thread.run_sync(...)` for a sync function (`mcp/server/mcpserver/utilities/func_metadata.py:162-164`, `mcp/server/mcpserver/tools/base.py:86,179`). All seven docket tools are plain `def` (`src/docket/mcp_server/server.py:158-212`).
- `uvicorn.Server.capture_signals` returns at once off the main thread (`uvicorn/server.py:332-334`), so a listener in a second thread installs no signal handler. `tests/integration/test_server.py:93-121` already runs `uvicorn.Server(uvicorn.Config(...)).run()` in a `threading.Thread`, polls `started` and stops it with `should_exit`.
- `run_service` (`src/docket/service.py:16-57`) checks the home zone, builds the API, installs one SIGTERM and SIGINT handler that only sets `stop`, starts the `docket-prune` thread, says its lines, starts `docket-loop` when a notifier is given, then blocks in `server.run_app` on the main thread; its `finally` sets the stop, joins each thread it started and restores the earlier handlers.
- `server.build_app` imports `open_store` by name (`src/docket/server.py:6`), and so does `mcp_server.server` (`:14`), which is why `tests/integration/test_service.py:140-155` can record only the loop's and the prune job's own `store.open_store` calls.
- Tokens: `clients.issue_token(client, *, replace=False)` refuses a name outside `CLIENTS` with `UNKNOWN_CLIENT_MESSAGE`, then writes `secrets.token_urlsafe(32)` to the Keychain item `client.<name>` (`src/docket/clients.py:19-32`); `client_tokens()` returns `{token: client}` for the names it iterates (`:35-42`). `CLIENTS` is `domain.API_CLIENTS` today (`:6`), `API_CLIENTS = (EMAIL_CLIENT,)` (`src/docket/domain.py:20`). `docket clients add` passes any string through to `issue_token` (`src/docket/cli.py:104-110`), so the command itself needs no change.
- The API's refusals, which this phase copies: 400 `{"error":"wrong_host"}` when the `Host` header is not `127.0.0.1:<port>` or `localhost:<port>` (`src/docket/web.py:41-49`), 401 `{"error":"unauthorized"}` with `WWW-Authenticate: Bearer` and `Cache-Control: no-store`, after an `hmac.compare_digest` against every known token (`:117-131`).
- `launchd.plan` writes exactly five `DOCKET_*` keys into `EnvironmentVariables` (`src/docket/launchd.py:65-71`) and `ProgramArguments = [str(program), "run"]` (`:58`), so a setting that `docket run` reads has to be added there or the installed service will not see it.
- `tests/integration/test_closed_lists.py` runs a child interpreter that rebinds `domain.API_CLIENTS` before importing `clients` and compares what `clients.CLIENTS` derived (`:25-39`, `:233-238`), and flags any module-level assignment whose target ends in `CLIENTS` and whose value holds the literal `"email"` outside `domain.py` (`:101-106`, `:266-273`).

## Owner's decisions

- **Stage 4 is replaced (2026-12-22, `docs/decisions.md:255-268`):** no Discord hook and no shared Discord service, ever. Hermes pulls and acknowledges over MCP and sends through Discord itself; MCP is served over local HTTP on 127.0.0.1 with a Keychain token, "in addition to or instead of the stdio server; its spec phase decides the details".
- **The nine answers for this phase (2026-12-22), all as recommended:**
  1. HTTP runs **beside** stdio; `docket mcp serve` and Conductor's path are untouched.
  2. **Its own listener**, a second `uvicorn.Server` in its own thread on the new `DOCKET_MCP_PORT` (default 8768, 1024 to 65535 as `DOCKET_WEB_PORT`), started only by `docket run`; `docket serve` is unchanged.
  3. **The token is the Keychain item `client.hermes`**, issued by `docket clients add hermes`, rotated with `--replace`, read once at listener startup. `domain.API_CLIENTS` stays `("email",)`, so the intake API refuses that token and only the MCP listener accepts it. `docket clients add` changes only as far as it must to accept the name.
  4. **No Hermes token yet:** `docket run` serves as today, starts no listener and says one line, `service.NO_MCP_LINE`.
  5. **Our own raw ASGI wrapper:** `hmac.compare_digest`, 401 `{"error":"unauthorized"}` with `WWW-Authenticate: Bearer`, the same 127.0.0.1-only host check as the API, nothing recorded or logged, the token never in a message, and it **must forward the `lifespan` scope** to the inner app.
  6. **The tools are identical**, from the one `build_server(settings)` definition.
  7. **`stateless_http=True`.**
  8. **`docket install` and the plist change** (a sixth `EnvironmentVariables` key, `DOCKET_MCP_PORT`); **`docket status` does not**.
  9. **No dependency is added and nothing is declared**; the wrapper imports only the standard library and the SDK, and `pip list` keeps its count.

## Architect's decisions

- **`src/docket/mcp_http.py`** is the new module, listed in `scripts/critical_modules.txt`. It holds the guard, the app and the listener; `mcp_server/server.py` keeps the tools and gains nothing.
- **The guard wraps, it does not mount.** Because `streamable_http_app()` takes no middleware, `guard` returns an ASGI callable in front of the SDK's app. Every scope whose `type` is not `"http"` is passed straight through, which is what starts the session manager: the inner app's lifespan is the only thing that calls `session_manager.run()`, and a guard that answered the lifespan itself would leave every call broken.
- **Bytes, not text, at the boundary.** The guard compares the raw header bytes (`scope["headers"]`) with `token.encode()` and with the allowed hosts encoded, so a header that is not ASCII can never raise inside `hmac.compare_digest`.
- **Host first, then the token**, as `web.py` orders them: a request from another host is refused before the guard looks at any credential, and a `wrong_host` answer carries no `WWW-Authenticate`.
- **The app is built on the main thread**, before any line is said and before the thread starts, so a failure to build refuses the start exactly as `server.build_app` does. The thread then only runs uvicorn.
- **The listener is started, stopped and joined the way `docket-prune` is**: a thread named `docket-mcp`, started before `server.run_app`, ended in the `finally` by setting `should_exit` and joining. It takes no signals, because `capture_signals` is a no-op off the main thread.
- **`json_response` keeps the SDK default (`False`)**, so answers are the SDK's normal `text/event-stream`; only `stateless_http` is set. Hermes uses an MCP client, which handles that transport.
- **`mcp_http` imports `docket.mcp_server.server` at module top**, not inside a function, so Phase 5c's import rule still holds. `cli.py` keeps its own lazy import for `docket mcp serve`.
- **`ALREADY_MESSAGE` keeps its exact text** by being derived (`domain.EMAIL_CLIENT + ALREADY_SUFFIX`), so only the two messages that must widen do.
- **The refusal body is compact JSON**, byte-identical to the API's (`{"error":"unauthorized"}`, no spaces).

## Requirements

1. **The setting.** `config.Settings` gains `mcp_port: int = Field(default=8768, ge=1024, le=65535)`, read from `DOCKET_MCP_PORT`. `config.MCP_PORT_MESSAGE = "DOCKET_MCP_PORT must be 1024 to 65535"` is added to the **end** of `_FIELD_MESSAGES`, so it is named only when no other field is bad.
2. **The client name.** `domain.HERMES_CLIENT = "hermes"` and `domain.MCP_CLIENTS = (HERMES_CLIENT,)`; `domain.API_CLIENTS` stays `(EMAIL_CLIENT,)`. `clients.CLIENTS` becomes `domain.API_CLIENTS + domain.MCP_CLIENTS` and must still derive from `domain` at import time, with no `"email"` literal in the assignment. `clients.UNKNOWN_CLIENT_MESSAGE` becomes `"Clients are: email, hermes."`, derived from `CLIENTS`; `clients.ALREADY_MESSAGE` keeps the value `"email already has a token; use --replace to issue a new one."` while `issue_token` names the client it refuses, so `issue_token("hermes")` twice says `"hermes already has a token; use --replace to issue a new one."`. `docket clients add` is otherwise unchanged.
3. **Two token readers.** `clients.client_tokens()` iterates `domain.API_CLIENTS` only, so a Hermes token never reaches the intake API. `clients.mcp_token() -> str | None` returns the secret `client.hermes`, or `None` when it is missing; a `KeychainUnavailable` propagates.
4. **The guard.** `mcp_http.guard(app, *, token: str, port: int)` returns an ASGI application that, for `scope["type"] == "http"`: refuses with 400 and the body `{"error":"wrong_host"}` when the `host` header is neither `127.0.0.1:<port>` nor `localhost:<port>`; otherwise refuses with 401, the body `{"error":"unauthorized"}` and `WWW-Authenticate: Bearer` unless the `authorization` header is exactly `Bearer ` followed by bytes equal to `token` under `hmac.compare_digest`; otherwise awaits `app(scope, receive, send)`. Both refusals carry `Cache-Control: no-store` and `Content-Type: application/json`, are compact JSON (`{"error":"unauthorized"}`, no spaces), and name no token, client or header value. **Every scope whose type is not `"http"` is passed to `app` unchanged**, the `lifespan` scope included.
5. **The app.** `mcp_http.MCP_PATH = "/mcp"` and `mcp_http.build_mcp_app(settings: Settings, token: str)` returns `guard(built.streamable_http_app(streamable_http_path=MCP_PATH, stateless_http=True), token=token, port=settings.mcp_port)`, where `built` is `mcp_server.server.build_server(settings)` called through its module. The seven tools are exactly those `build_server` registers; this phase adds, renames and removes none.
6. **The listener.** `mcp_http.make_listener(app, port: int) -> uvicorn.Server` returns a server configured with `host="127.0.0.1"`, the given `port`, `lifespan="on"`, `access_log=False`, `server_header=False`, `proxy_headers=False` and `log_level="warning"`, not yet started. It binds nothing until something calls `run()`.
7. **The service.** `service.MCP_THREAD = "docket-mcp"` and `service.NO_MCP_LINE = "MCP is not served: run docket clients add hermes."`. After `server.build_app(settings)` and before anything is said, `run_service` reads `clients.mcp_token()` and, when it is not `None`, calls `mcp_http.build_mcp_app(settings, token)` on the main thread, each through its module. Immediately after the `Serving on ...` line it says `f"MCP on http://127.0.0.1:{settings.mcp_port}{mcp_http.MCP_PATH}"` when there is a token and `NO_MCP_LINE` when there is none, before the notifier line. With a token it then makes the listener through `mcp_http.make_listener` and starts one thread named `MCP_THREAD` whose target is the listener's `run`, before `server.run_app`.
8. **Stopping.** When `server.run_app` returns or raises, `run_service` sets the listener's `should_exit` and joins the `docket-mcp` thread before it returns or re-raises, together with the stop event and the other threads; nothing it started is left running. A service that refuses to start (no zone, no client token) builds no app, makes no listener and starts no thread.
9. **The install.** `launchd.plan` writes a sixth `EnvironmentVariables` key, `"DOCKET_MCP_PORT": str(settings.mcp_port)`; `docket install`, its lines, the plist's other keys, `docket uninstall` and `docket status` are unchanged.
10. **Same answers everywhere else.** `docket mcp serve`, its tools and their annotations, `docket serve`, the intake API, the loop, the prune job, `docket status` and every stored row are unchanged, and the listener binds only 127.0.0.1. No package is added to `pyproject.toml`.
11. **Given markers**: the five new given test files carry 28 strict `xfail` markers (`test_settings_mcp_port.py` 4, `test_clients_hermes.py` 5, `test_mcp_http.py` 9, `test_service_mcp.py` 6, `test_cli_run_mcp.py` 4) and the ten re-pinned files carry 11 more, each with the reason `Phase 4a given test: remove this marker`, one line each. Delete all 39 once requirements 1 to 10 are done, and nothing else in those files. Then append the progress entry for `## Phase 4a: MCP over local HTTP (YYYY-MM-DD)` to `docs/progress.md`.

## Given files

Already committed with this spec; never change them, except the markers of requirement 11.

| File | What it is |
|---|---|
| `tests/unit/test_settings_mcp_port.py` | New: `DOCKET_MCP_PORT` (4 functions, 15 tests) |
| `tests/unit/test_clients_hermes.py` | New: the Hermes token and the two token readers (5 functions, 5 tests) |
| `tests/integration/test_mcp_http.py` | New: the guard as plain ASGI, and the real listener on a free port (10 functions, 26 tests, the last added by the correction below) |
| `tests/integration/test_service_mcp.py` | New: `run_service` with the listener doubled (6 functions, 7 tests) |
| `tests/e2e/test_cli_run_mcp.py` | New: `docket run`'s lines and the port setting (4 functions, 4 tests) |
| `docs/verification/probe-04a.py` | The verifier's probe |

Re-pinned tests of earlier phases, each with one marker and the new expected value already written in:

| File | Test | Re-pinned because |
|---|---|---|
| `tests/unit/test_clients.py` | `test_the_names` | `CLIENTS` and `UNKNOWN_CLIENT_MESSAGE` widen (requirement 2) |
| `tests/e2e/test_cli_clients.py` | `test_an_unknown_client_is_refused` | the refusal now lists both names |
| `tests/integration/test_domain_schema.py` | `test_token_issuance_stays_email_only` | `CLIENTS` widens while `API_CLIENTS` does not |
| `tests/integration/test_web_identity.py` | `test_no_new_production_client_is_enabled` | the same, from the API's side |
| `tests/integration/test_closed_lists.py` | `test_derived_values_follow_domain` | the child's derived `clients.CLIENTS` gains `hermes` |
| `tests/unit/test_launchd_plan.py` | `test_the_plan_holds_the_program_the_settings_and_nothing_else` | the sixth plist key (requirement 9) |
| `tests/e2e/test_cli_install.py` | `test_install_writes_the_settings_this_command_ran_with` | the same, through the CLI |
| `tests/integration/test_service.py` | `test_without_a_notifier_only_the_api_runs` | `said` gains `NO_MCP_LINE` |
| `tests/integration/test_service.py` | `test_with_a_notifier_the_loop_runs_beside_the_api` (3 tests, 1 marker) | the same |
| `tests/integration/test_service_prune.py` | `test_the_prune_job_runs_without_a_notifier` | the same |
| `tests/e2e/test_cli_run.py` | `test_run_says_where_and_that_reminders_wait` | `docket run`'s stdout gains the line |

The given tests check that:

- the MCP port defaults to 8768, reads four good values and refuses nine bad ones with the constant message and no cause, and is named only after every other bad setting;
- a Hermes token is issued, read back by `mcp_token()`, rotated only with `--replace`, and never appears in `client_tokens()`; a Keychain failure is not hidden;
- the guard answers 401 for ten shapes of a missing, wrong, mis-scheme or non-ASCII credential and 400 for six foreign hosts, takes both names of this machine, never lets a refused request reach the inner app, never carries the token in any message, and **forwards the `lifespan` scope untouched**;
- the listener is configured for 127.0.0.1 with the lifespan on and is not started by being made;
- Hermes lists exactly the seven tools over real HTTP on a free port, through `streamable_http_client` with an `Authorization` header, and the same listener answers 401 without a token;
- `run_service` says the MCP line or `NO_MCP_LINE`, builds the app on the main thread before any line, runs the listener in a `docket-mcp` thread beside the API, stops and joins it when the server returns or raises, and builds nothing when the service cannot start;
- `docket run` prints the three lines, takes the port from the setting and refuses a bad one.

Given test count: **57** new (the five files above; 56 before the correction below). Before you start they cannot be collected; that is why the Start command ignores them.

## Tests to write

None are required: the given tests and the probe cover requirements 1 to 10 and every line and branch they need. If a private helper you add has a branch they miss, cover it in a new `tests/integration/test_mcp_http_more.py`, never by changing a given test.

## Scope

| Path | Change |
|---|---|
| `src/docket/mcp_http.py` | create: requirements 4 to 6 |
| `src/docket/domain.py` | edit: requirement 2 (the two new names) |
| `src/docket/clients.py` | edit: requirements 2 and 3 |
| `src/docket/config.py` | edit: requirement 1 |
| `src/docket/service.py` | edit: requirements 7 and 8 |
| `src/docket/launchd.py` | edit: requirement 9 |
| `scripts/critical_modules.txt` | edit: add `mcp_http.py` |
| `tests/unit/test_settings_mcp_port.py` | delete the 4 markers only |
| `tests/unit/test_clients_hermes.py` | delete the 5 markers only |
| `tests/integration/test_mcp_http.py` | delete the 9 markers only |
| `tests/integration/test_service_mcp.py` | delete the 6 markers only |
| `tests/e2e/test_cli_run_mcp.py` | delete the 4 markers only |
| `tests/unit/test_clients.py`, `tests/unit/test_launchd_plan.py`, `tests/integration/test_closed_lists.py`, `tests/integration/test_domain_schema.py`, `tests/integration/test_service.py`, `tests/integration/test_service_prune.py`, `tests/integration/test_web_identity.py`, `tests/e2e/test_cli_clients.py`, `tests/e2e/test_cli_install.py`, `tests/e2e/test_cli_run.py` | delete the 11 markers only (1 each, 2 in `test_service.py`) |
| `tests/integration/test_mcp_http_more.py` | create, only if you need it |
| `docs/progress.md` | append your entry |

## Out of scope

- The outbox tools (list queued sends, claim, acknowledge sent, report failed) and the problems and status tool, and running the loop without a notifier: **4b**.
- `snooze_task`: **4c**. The keyed `approve` tool, proposals and `list_proposals`: **Stage 10**.
- Any change to `docket status`, to `problems.py`, to the `loop_status` row or to the schema; no migration.
- Any change to the stdio server: `docket mcp serve`, `build_server`'s tools, their descriptions, annotations or output schemas, and `serve()`.
- Rate limits, request logging, per-call auditing of MCP reads, a second MCP token, OAuth, `AuthSettings`, `TokenVerifier`, session or idle expiry, and `json_response=True`.
- Any new dependency, any change to `pyproject.toml`, and mounting the MCP app inside the FastAPI intake app.
- Restarting a listener thread that ended, a join timeout, a daemon thread, and any logging.
- Any change to a given file beyond the markers, to `AGENTS.md` or to the design docs.

## Rules that bite

- **The lifespan must reach the inner app.** `streamable_http_app()`'s only way to start the session manager is its own lifespan (`mcp/server/lowlevel/server.py:851`). A guard that handles or swallows a scope whose `type` is not `"http"` leaves every MCP call broken, and `make_listener` must keep `lifespan="on"`.
- **The token is never in a message or a log.** No refusal, exception, line or header names the token, the client or the presented value; the guard records nothing and logs nothing. Compare with `hmac.compare_digest` on bytes, never with `==`, and never decode a credential for comparison.
- **Secrets come only from the Keychain**, through `docket.keychain`, read once at startup. Never from an environment variable, a file or an argument default.
- **Network**: the listener binds only 127.0.0.1, through `make_listener`; the app has no outbound path and never contacts Hermes, which only calls in. Tests touch no network beyond 127.0.0.1 and must not reach a real Hermes.
- **Tests replace the Keychain** with `fake_keychain` and talk to the listener with `httpx2` on 127.0.0.1 only. `mcp.Client` has **no** `headers` parameter (`mcp/client/client.py:288,335`), so the authenticating test goes through `streamable_http_client(url, http_client=httpx2.AsyncClient(headers=...))` (`mcp/client/streamable_http.py:713-726`); `httpx2` is already a dev dependency.
- **Error messages are constant text plus identifiers**: only `{"error":"wrong_host"}`, `{"error":"unauthorized"}`, the existing settings and client messages, and the three service lines. A title, a body and a header value are never echoed.
- **Titles stay untrusted** plain text of at most 100 characters: this phase renders none and changes no tool output.
- **No telemetry**: no tracing, metrics or exporter is configured for the listener, and the SDK's OpenTelemetry API stays a no-op.
- **Time from one place**: `mcp_http.py` reads no clock and allocates no id.
- **Critical modules**: `mcp_http.py` (once listed), `config.py`, `clients.py`, `domain.py`, `service.py` and `launchd.py` are critical; every line and branch is covered, with no `pragma: no cover`.
- If you stop before finishing, still write the progress entry with a `Stopped:` first follow-up (`docs/phase-conventions.md`, "When you stop").
- Commands start with `.venv/bin/python`; no bare `python3`, `pytest` or `ruff`.

## Acceptance

| Command | Must show |
|---|---|
| the Start command above (before you start) | `2159 passed, 13 xfailed` |
| `.venv/bin/python scripts/check.py --first core` | last line `All checks passed.`; summary lists `tests (core): passed`; at least 2229 passed, 0 failed, 0 skipped, 0 xfailed |
| `.venv/bin/python -m pytest tests/unit/test_settings_mcp_port.py tests/unit/test_clients_hermes.py tests/integration/test_mcp_http.py tests/integration/test_service_mcp.py tests/e2e/test_cli_run_mcp.py --no-cov -q` | `57 passed` |
| `.venv/bin/python -m coverage report --include=src/docket/mcp_http.py,src/docket/service.py,src/docket/clients.py,src/docket/config.py,src/docket/domain.py,src/docket/launchd.py --fail-under=100`, right after `check.py` | exit 0, `TOTAL` at `100%` |
| `.venv/bin/python docs/verification/probe-04a.py` | last line `FAILURES 0` |
| `grep -c "^## Phase 4a: " docs/progress.md` | `1` |
| `.venv/bin/python scripts/check_reports.py --phase 4a` | `Reports OK.` |
| `.venv/bin/python -m pip list --format=freeze \| wc -l` | the same count as before this phase (`52` when Phase 5g measured it): no package is added. `\|` is a `|` in the command |
| `git diff HEAD --stat -- docs/verification/probe-04a.py tests/fakes.py tests/support.py tests/conftest.py tests/sections.toml tests/mcp_cases.py tests/notifier_cases.py docs/reviews AGENTS.md pyproject.toml scripts/check.py src/docket/mcp_server/server.py src/docket/server.py src/docket/web.py src/docket/reminders.py src/docket/pruning.py src/docket/store.py src/docket/schema.py src/docket/views.py src/docket/problems.py` | no output |
| `git diff HEAD --numstat -- tests/unit/test_settings_mcp_port.py tests/unit/test_clients_hermes.py tests/integration/test_mcp_http.py tests/integration/test_service_mcp.py tests/e2e/test_cli_run_mcp.py` | `0	4`, `0	5`, `32	9`, `0	6` and `0	4` for those files, in that order (the markers, plus the correction's 32 added lines in `test_mcp_http.py`) |
| `git diff HEAD --numstat -- tests/unit/test_clients.py tests/unit/test_launchd_plan.py tests/integration/test_closed_lists.py tests/integration/test_domain_schema.py tests/integration/test_service.py tests/integration/test_service_prune.py tests/integration/test_web_identity.py tests/e2e/test_cli_clients.py tests/e2e/test_cli_install.py tests/e2e/test_cli_run.py` | `0	1` for each of the ten, except `0	2	tests/integration/test_service.py` |
| `git status --short` | only the Scope paths |

### Searches

Each prints nothing.

```zsh
git grep --untracked -n -E 'import (socket|ssl|http|urllib|requests|httpx)([^A-Za-z_]|$)|from (socket|ssl|http|urllib|requests|httpx)([^A-Za-z_]|$)' -- src
git grep --untracked -n -E 'print\(|logging|logger|warnings\.warn' -- src ':!src/docket/cli.py'
git grep --untracked -n -E 'datetime\.now|datetime\.utcnow|date\.today|time\.time\(|from docket\.(clock|ids) import' -- src ':!src/docket/clock.py'
git grep --untracked -n -E 'pragma: no cover|noqa' -- src/docket/mcp_http.py src/docket/service.py src/docket/clients.py src/docket/config.py src/docket/domain.py src/docket/launchd.py
git grep --untracked -n -E 'AuthSettings|TokenVerifier|BearerAuthBackend|auth_server_provider|json_response=True|issuer_url' -- src
git grep --untracked -n -E '0\.0\.0\.0|\[::\]' -- src/docket/mcp_http.py
git grep --untracked -n -E 'token ==|== token|token!=|!= token|str\(token\)|f".*token' -- src/docket/mcp_http.py
git grep --untracked -n -E 'daemon|excepthook|\.join\([^)]' -- src/docket/service.py
git grep --untracked -n -E '^[[:space:]]+(from|import) docket' -- src/docket/mcp_http.py src/docket/service.py
git grep --untracked -n -E 'stateless_http=False|session_idle_timeout|max_sessions|event_store' -- src
```

## Corrections

**2026-12-22, after the phase passed** (review `docs/reviews/phase-04a-mcp-over-http.md`: PASS, 0 findings, 2228 tests). Spot check S5 of the verification guide — mutating `stateless_http=True` to `False` in `build_mcp_app` — failed no test, so neither requirement 5's `stateless_http=True` nor the owner's decision 7 was pinned by anything: every other test either drives the guard directly or goes through an SDK client that negotiates a session happily in either mode.

One test was added to the given file `tests/integration/test_mcp_http.py`:

- `test_a_call_carries_no_session_because_the_listener_is_stateless` sends one authenticated `tools/list` POST to the real listener with **no** `initialize` before it, **no** session id and **no** `MCP-Protocol-Version` header, and requires `(200, False)` for `(status, "mcp-session-id" in headers)` plus the seven tool names in the result.
- It discriminates because the manager builds the stateless transport with `mcp_session_id=None` and a born-ready connection, which needs no `initialize` (`mcp/server/streamable_http_manager.py:206-243`), while the stateful path mints a session id for a request that carries none (`:289-300`, `:312-313`). The header must be absent, because an `MCP-Protocol-Version` outside the handshake set routes the request past that split altogether (`:192-198`).
- It carries **no** `xfail` marker: the code it pins already exists, so the marker counts in requirement 11 (28 new, 11 re-pinned, 39 in all) are unchanged.

The counts above are updated with it: `test_mcp_http.py` holds 10 functions and 26 tests, the given test count is 57, the full run is at least 2229, and `git diff HEAD --numstat` for that file shows `32	9` (32 lines added here, the 9 marker lines the coder deleted). No file under `src/` changed. The guide's S5 row now names this test and states its real failure.
