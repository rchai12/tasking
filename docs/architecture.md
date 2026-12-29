# Architecture

This is the design as it stands. What is built and what comes next is in `docs/roadmap.md`; why each choice was made, with its date, is in `docs/decisions.md`; how a part was built is in its phase spec under `docs/phases/`. Parts not built yet carry the stage that adds them.

## Goal

`docket` is the single source of truth for tasks, reminders and calendar sync for one person. Tasks arrive already approved (from the email service), as proposals you approve through Hermes, or from you directly. The app reminds you until each task is done or cancelled, and writes approved deadlines to one calendar. The app never contacts Discord: it is exposed through MCP, and Hermes pulls what is due, acknowledges it and sends the messages itself.

## Principles

1. **Nothing without approval.** A task exists only after an approval by you: in the source that sent it, by a keyed MCP call from Hermes relaying your decision on a proposal, or by your own command. The app never creates or edits a task on a timeout, from a calendar change, or by guessing.
2. **No model.** Every rule is code. The app makes no model call and holds no prompt.
3. **A reminder is never lost.** Reminders are rows in a table with a fire time and a sent time; a loop queues what is due as posts and digests for Hermes to claim and acknowledge. Nothing lives in memory, so a restart, a crash or an outage only delays a reminder.
4. **Everything is retry-safe.** Every create is keyed, every send is claimed before it goes out, and every MCP call is safe to repeat.
5. **One code path per action.** `docket done` and Hermes's MCP calls (such as `complete_task`) all reach the same function and write the same audit row.
6. **Least data out.** The calendar receives only an approved title and time. Hermes receives only titles, times and fixed text.

## Components

```mermaid
flowchart LR
    MR[Email service] -->|POST /tasks, approved| API[Intake API]
    HE[Hermes] -->|local HTTP MCP, Keychain token| MCP
    CAM[Cameras, later] -->|POST /proposals| API
    API --> CORE[Tasks core]
    MCP --> CORE
    CLI[docket CLI] --> CORE
    CORE --> DB[(SQLite)]
    DB --> RE[Reminder engine]
    RE -->|queues posts and digests| DB
    MCP -->|list, claim, ack, fail| DB
    CORE --> CS[Calendar sync]
    CS -->|write| GC[Google: Tasks calendar]
    CS -->|read| CAL[Google, iCloud via EventKit helper, Outlook]
```

| Component | Job | Built |
| --- | --- | --- |
| Tasks core | Creating, changing and ending tasks; the state rules; the audit log. Every other component calls it | Yes (`docket.core`) |
| Intake API | FastAPI on 127.0.0.1: approved tasks and follow-up links; proposals later. Each client signs in with its own token | Tasks and links (`docket.intake`, `web`, `server`) |
| MCP server | Read tools and keyed write tools, served over a local HTTP endpoint with a Keychain token (client `hermes`) for Hermes, the only client of the tools. `docket mcp serve` (stdio) stays in the code with no client today; removing it is a later decision | Read tools; create, complete and cancel in 6d; change_deadline and plan_work_time in 6e; HTTP for Hermes in Stage 4 (4a to 4d) |
| Reminder engine | Plans reminders for each task, and every 30 seconds queues what is due as posts and digests; today it sends through a notifier, and the loop will run without one so Hermes claims what it queued | Yes, through a fake notifier (`docket.reminders`) |
| Outbox for Hermes | MCP tools to list queued sends, claim, acknowledge and report failure | Planned (Stage 4, replaced) |
| Calendar sync | Writes deadline and work-time events to the Tasks calendar through a queue; reads every connected calendar live | Stages 7 to 9 |
| CLI | `docket` commands; thin, with no decisions | See below |

The CLI today: `docket version`; `docket serve` (the intake API); `docket mcp serve`; `docket clients add <client> [--replace]` (prints a new token once and stores it in the Keychain); and `docket tasks add`, `list [--all]`, `show`, `start`, `done`, `cancel`, `reopen`, `edit` (title and deadline) and `plan` (the work time). Task commands need `DOCKET_TIME_ZONE`, write only through `docket.core`, treat a repeat as no change (exit 0), and refuse with one plain sentence on stderr and exit code 1. `docket run`, `docket status`, `docket audit`, `docket proposals` and the calendar sign-ins come with their stages.

## Stack

| Concern | Choice | Notes |
| --- | --- | --- |
| Language | Python 3.12, run as `.venv/bin/python` | |
| Storage | Standard library `sqlite3`, plain SQL, numbered migrations tracked in `PRAGMA user_version` | As in the email service |
| API | FastAPI on 127.0.0.1, port `DOCKET_WEB_PORT` (default 8767), its own telemetry switched off in code | Host check (`127.0.0.1:<port>` and `localhost:<port>` only), as in `finances` |
| Outgoing HTTP | httpx (from Stage 7) | Google, Microsoft Graph |
| Tools Hermes calls | `mcp` Python SDK, pinned `>=2.3,<2.4`, local HTTP on 127.0.0.1 for Hermes; stdio kept, unused | The same SDK as `finances` |
| Settings | `pydantic-settings`, prefix `DOCKET_` | `DATA_DIR`, `TIME_ZONE`, `WORK_MINUTES`, `WEB_PORT` today |
| Commands | `typer` | |
| Secrets | The login Keychain, service `docket`, through `docket.keychain` | Client tokens; Hermes's MCP token and calendar refresh tokens later |
| Tests and lint | `pytest`, `pytest-cov`, `ruff` | |

The data folder is `DOCKET_DATA_DIR`, by default `~/Library/Application Support/docket`, mode `0700`; the database file is `docket.sqlite3`, mode `0600`, created at that mode before SQLite opens it (Phase 5a); SQLite gives new `-wal` and `-shm` files the database's mode, and the store makes leftover ones `0600` on open. Unlike the email service's data, it holds no email text, so it is backed up by Time Machine.

Settings errors name the setting with a fixed sentence (`DOCKET_TIME_ZONE is not set`, `DOCKET_WEB_PORT must be 1024 to 65535`); when several fail, the first of data folder, time zone, work minutes and port wins, and anything else is `Invalid docket settings.`, never library text.

## Data model

Built tables (migrations 1 to 6):

| Table | Holds |
| --- | --- |
| `tasks` | id, title, state, deadline (UTC instant and IANA zone, or none), whether a time was given, planned work time (start as a UTC instant and zone, and length in minutes, or none), source (`email`, `agent` (Hermes), `proposal`, `owner`), the source's reference (for email: provider, message id, link), created and updated times |
| `audit_log` | Every change: when (UTC), what, who or what caused it (command, `agent` (Hermes), email), before and after as canonical JSON |
| `request_keys` | Each keyed request's client and key (unique per client), its request as canonical JSON, and the task (and link) it made |
| `links` | Follow-up emails on a task (the email service's `/links`): provider, message id, link |
| `reminders` | task, kind, fire time, the planning instant, and claimed, sent and voided times |
| `posts`, `post_reminders` | Each notice sent through the notifier: task, retry key, the newest reminder's kind, the missed count, queued, claimed and sent times; each reminder belongs to at most one post |
| `digests`, `digest_tasks` | One daily digest per home day: its day, retry key, queued, claimed and sent times, and the tasks it was queued with |

Planned tables: `proposals` (Stage 10: source, title, optional deadline, evidence quote, confidence, state, the task it became); `calendar_links` and `calendar_queue` (Stage 7: each event's kind, calendar, id and last written title and time; the writes waiting to be sent) (planned for Phase 7a). There are no `alerts` or `problems` tables: problems are derived on read (`docket.problems.find_problems`, over `loop_status` and the send queue), and Stage 7 adds the codes `calendar_queued`, `calendar_failing` and `google_token_expired` the same way. Reminders gain a held flag in Stage 9.

**Ids.** Internal rows use SQLite-assigned, never-reused row numbers shown with a letter: tasks `t1`, links `l1`, reminders `r1`. Outbound retry keys come from `docket.ids.new_id()`, are stored once with the post or digest they send, and are reused on every attempt. Task ids fit the email service's rule (ASCII letters, digits, `-` and `_`).

**Titles** are 1 to 100 characters with no leading or trailing whitespace and no control, format or line-separator characters (Unicode categories Cc, Cf, Zl, Zp); a title that breaks the rule is refused, never rewritten.

**Email references** are plain text: `message_id` is 1 to 512 code points and `link` 1 to 2,048, with no Cc, Cf, Zl or Zp characters, never trimmed, normalized or parsed as a URL. `docket.references` holds the rule for the core and for the upgrade check.

**Never deleted.** Tasks, audit rows, reminders, posts and digests are never removed, and their contents (a reminder's plan, a post's members) never change; triggers enforce this. Links and keys of tasks ended more than a year ago will be pruned by the service (Stage 5).

## Store (`docket.store`, critical)

- **One file.** `docket.sqlite3` in WAL mode with a 5-second busy timeout, so the API, the CLI, the MCP server and later the service can each open it.
- **One transaction per change.** Every write runs inside `Store.transaction()` (`BEGIN IMMEDIATE`), so a change, its audit row and its reminder rows commit together or not at all.
- **Startup.** An exclusive flock on `docket.sqlite3.startup.lock` (empty, mode `0600`, never removed) is held from before SQLite opens until setup and migrations finish, so two processes never migrate at once; a failure to take it is `store startup unavailable`. Each migration checks the schema version under `BEGIN IMMEDIATE` and runs in its own transaction. A failed start closes its connection.
- **Migrations.** 1 tasks and the audit log; 2 links and request keys; 3 bounds stored references, rebuilding `tasks` and `links` without changing ids, audit rows or keys, and stops with `invalid stored reference: <id> <field>` on a bad legacy row instead of repairing it; 4 reminders, backfilling each open or in-progress task's plan once from its stored state; 5 posts; 6 digests.
- **Table modules.** Each table's SQL lives in a private module (`_store_tasks`, `_store_audit`, `_store_links`, `_store_keys`, `_store_reminders`, `_store_posts`, `_store_digests`) that receives the Store's connection and never opens one, manages a transaction or decodes values. `Store` keeps the public records, the checks and the encoding. Column names come from fixed internal lists; every value is a bound parameter.
- **Stored values are checked when read.** A task, reminder, post or digest whose times are not UTC or whose zone is not exact raises a constant `StoreError` naming only the row (`invalid stored task time: t3`), never repaired, never left out of a result. The CLI shows it as a plain refusal. From Phase 5a, audit, link and request-key rows are checked the same way (`invalid stored audit entry: t3`, `invalid stored link: l2`, `invalid stored request key: t3`, a key row naming its task, never its key), through one private id parser and one time decoder shared by every reader; JSON that is not an object is malformed too.
- **One JSON writer.** `docket.serialization.canonical_json` (sorted keys, unescaped Unicode, compact) writes audit snapshots and saved request bodies and compares retries.

## Shared rules

`docket.domain` is the one source for the closed lists and limits: states and their labels with the open and ended split, sources and the actor each implies, the email client and the clients, actions, providers, reminder kinds with the work and deadline split, the forbidden character categories, the title, key and work-time bounds, and the 30-minute due window. `domain.valid_request_key` is the one retry-key check; each caller keeps its own refusal. Other modules derive from these names and never spell the lists again, except the planner's `Literal` and the notice table, which tests compare with `domain`. The schema's CHECKs stay literal SQL, and tests compare them with `domain`. `docket.parsing` reads dates (`YYYY-MM-DD`) and times (`HH:MM`) strictly with a fixed-text `ParseError`, which the CLI and intake turn into their own messages. `domain.zone_names()` is the one set of exact zone names.

## Task states

Stored states are **open**, **in progress**, **done** and **cancelled**. **Due** and **overdue** are worked out from the deadline and the clock when read; they are never stored. Time passing can make a task overdue but never done.

| From | Event | To |
| --- | --- | --- |
| open | Working on it | in progress |
| open, in progress | Done | done |
| open, in progress | Cancel | cancelled |
| done, cancelled | Reopen | open (any time; its reminders are planned again) |
| done, cancelled | anything else | no change; the call is answered with the task's state |

Only done and cancelled stop reminders. A new deadline, a new work time, a snooze or a title edit keeps the state.

`docket.core` is the only code that creates or changes a task: `create_task`, `create_task_once` (keyed, for intake and Hermes), `add_link` (keyed), `change_state` (start, done, cancel, reopen) and `edit_task` (title, deadline, work time). Each runs in one store transaction with its audit rows and reminder changes; both create paths share one private insert-and-audit helper. A repeat (Done on a done task, the same title again) reports no change and writes nothing. An ended task must be reopened before an edit, a change that leaves a work time ending after the deadline is refused, and past dates are allowed. Refusals are constant codes: `unknown_task`, `invalid_title`, `invalid_source`, `invalid_reference`, `invalid_actor`, `invalid_action`, `invalid_client`, `invalid_key`, `key_reused`, `task_ended`, `work_after_deadline`, `invalid_reminder_plan`, and from Phase 6c `invalid_deadline` and `invalid_work`: the three functions that take a deadline or work time refuse one that is not a `Deadline`, `WorkTime` or `None` before they read the clock or the store. `views.refusal_text` has a sentence for every code and raises `KeyError` for any other; a test walks every code `core` defines.

## Time rules (`docket.deadlines`, critical)

- A deadline is a UTC instant plus the IANA zone it was given in, named exactly as `zoneinfo.available_timezones()` lists it. It is a fixed instant: travelling does not move it.
- A wall time that doesn't exist (the spring-forward hour) moves forward; one that happens twice (the fall-back hour) is the first. Both are Python's `fold=0`.
- A deadline is upcoming before its instant, due for the 30 minutes after it (until the first late reminder), then overdue.
- A date with no time gets 17:00 in the given zone. The task remembers that no time was given, and displays show "Fri Nov 20 (17:00, no time given)".
- A planned work time is a start instant plus a length of 5 to 720 real minutes (default `DOCKET_WORK_MINUTES`, 60), on one day. It must end by midnight of that day in its zone, and by the deadline when there is one. A task has at most one planned work time.
- Times are shown in your zone (`DOCKET_TIME_ZONE`, which has no default: a command that needs it refuses with `DOCKET_TIME_ZONE is not set`), and also in the zone a deadline or work time was set in when that differs: `Fri Nov 20 17:00 EST (Sat Nov 21 07:00 JST where set)`. Names are English whatever the locale, the year appears only when it isn't this year, and a deadline with no time given says so. `docket.views` is the one place that writes this text.
- Every offset (1 hour before, 30 minutes after) is computed from the stored instant. Days, such as the daily digest, are counted in your zone (`DOCKET_TIME_ZONE`), so daylight-saving changes never shift a reminder.

## Intake

### Approved tasks (the email service's contract)

`POST /tasks` with `Authorization: Bearer <client token>` and `Idempotency-Key: <key>`, and a JSON body:

| Field | Notes |
| --- | --- |
| source | Must be the source the token allows (`email` for the email service) |
| title | 1 to 100 characters of plain text |
| deadline | `null`, or `date` (YYYY-MM-DD), `time` (HH:MM or `null`) and `time_zone` |
| provider, message_id, link | The email's reference, stored with the task |

- **201** `{"id": ...}` for a new task; **200** with the same id when the key is sent again with the same body; **409** when the key is sent again with a different body; **400** for a missing `Idempotency-Key` (1 to 200 characters); **401** for a missing or wrong token; **422** for an invalid body (exactly the fields above, every text field a JSON string). Every refusal body is `{"error": <code>}`. These match the email service's `FakeTasksApp`, plus 401.
- The task is created **open** with its reminders planned, in one transaction (its calendar write joins it in Stage 7).

`POST /tasks/<id>/links` adds a follow-up email to a task, keyed the same way, with exactly `source`, `provider`, `message_id` and `link`: 201 `{"id": ...}` (the link's id), 200 with the same id on repeats, 409 for the same key with another task or body, 404 for an unknown task.

How a request is handled:

- The bearer token is matched to a client identity, and that identity, never the body, is passed to `docket.intake` as `client`. These routes are email-only: any other identity is 422 `invalid_client`.
- The body is read as a stream and refused past 65,536 bytes, whatever `Content-Length` says. Size, then key, then JSON are checked before the store is touched.
- The store work runs on one framework worker thread, which opens the store, calls intake and closes it, so a SQLite wait never blocks the event loop.
- `docket.intake` (`accept_task`, `accept_link`) has no HTTP in it: it returns the status and body above.
- Tokens are read once when the server starts, so `docket clients add --replace` takes effect at the next start.

A token is always required. The email service's stub sends none today; its Phase 3c adds it, so 3c must land before the two are connected.

### Tasks from Hermes

There is no second approved-task source besides the email service. Hermes may call `create_task` and the other write tools over MCP (see [MCP tools](#mcp-tools-for-hermes)) to relay your decision. They use the same core function as `POST /tasks`, with source `agent` (the `agent` actor is Hermes). Each carries a `request_key` that Hermes chooses, so a call retried after a timeout updates nothing twice.

### Proposals (Stage 10)

`POST /proposals` with a source, title, optional deadline, evidence quote and confidence. A proposal is queued for Hermes to read (`list_proposals`); only a keyed `approve` MCP call from Hermes, relaying your decision (or `docket proposals approve`), makes it a task. The app cannot verify who Hermes's user is. One follow-up after 30 minutes, then it waits in the daily digest. Nothing is created on a timeout. No source sends proposals in v1; cameras will.

## Reminder engine (`docket.reminders`, critical)

Each task with a deadline or a work time gets planned reminders:

| Kind | When | Message |
| --- | --- | --- |
| `before` | 1 hour before | "Are you working on this?" |
| `due_soon` | At creation, instead of `before`, when the deadline is under an hour away | "This is due soon." |
| `due` | At the deadline | "This is now due." |
| `late` | 30 and 60 minutes after, then at 2, 3 and 4 hours, then at 8 and 12 hours | "This is late." |
| `start` | At the planned work time's start | "Time to start." |
| digest | Daily at the digest time (07:00 by default) | Every open task 12 hours past its deadline (past its last late reminder); pending proposals from Stage 10 |

Hermes answers a reminder through the MCP write tools (done, snooze, new deadline, cancel); the app shows no buttons.

**Planning** is pure: `plan_reminders(task, now)` returns the plan from the task and the instant it was approved or changed, with no store, clock or ids. Past slots stay in the plan, so a catch-up can count them; `due_soon` exists only for a future deadline under an hour away; a plan sorts by fire time, then kind. An offset that cannot be represented is `invalid_reminder_plan`.

**Stored plans.** The core writes the plan in the same transaction as the task change. Done and Cancel void the pending rows; Reopen adds a fresh plan; a real deadline edit replaces the deadline rows and a work-time edit the `start` row; anything else keeps them. Restarts read the stored rows and never plan again, so a warning is never recreated.

**Sending** (`send_due`): one clock read; in one transaction, each task's due, unqueued reminders become one post with a key from `ids.new_id()` (a reminder is claimed once, when it is queued), and every unsent post with no claim, or a claim older than 5 minutes, and a live reminder is claimed. Each claimed post's notice then goes through the `Notifier`: marked sent on success, its claim released on `NotifierError` and retried next pass with the same key. (Planned: the loop runs with no notifier, queuing posts and digests only, and Hermes claims and acknowledges them over MCP; an outbox-backed `Notifier` is added later and the protocol stays.) Two or more due reminders in one post read "Missed while docket was offline: N reminders." plus the newest reminder's line; only reminders that came due after they were planned count as missed. Delivering once per key is the notifier's contract, so a crash mid-send and a second loop never show a notice twice.

**The digest** (`send_digest`): one clock read and the home day's slot (the caller passes the digest time; `DOCKET_DIGEST_TIME` arrives with `docket run`). From the slot on, the day's digest is queued once with its overdue tasks, claimed the same way as a post while it is unsent and still has an overdue member, and sent as "Still open past their deadlines: N tasks." with those tasks in deadline order. A day with nothing overdue sends and stores nothing; a missed slot goes out on the first pass later that home day, never for an earlier day; a retry leaves out tasks that have ended.

**The loop** (`run_loop`): check the caller's stop, run one pass, wait 30 seconds on the stop, repeat. A pass (`run_pass`) runs sending and then the digest, each in its own `except Exception`, and returns `PassResult(sent, digest, failed, skipped)`; an unexpected error never stops the loop, and each half fails alone. Sending visits the tasks `Store.pending_task_ids` names (read from row numbers only) and queues and claims each task's posts in its own transaction, so a row that raises `StoreError` skips only its task, which `skipped` names; posts are then sent in post-number order. A digest emptied between its claim and its send is marked sent without a send. A crash is not caught; the claims make the retry safe. The loop owns no store and reads no settings. After each pass (Phase 5f) the loop reads one more clock time and, in one transaction, reads and replaces the one `loop_status` row: the pass time, what was sent, the skipped ids, and each half's count of consecutive failing passes (a skip counts against the reminders half), carried on across restarts; a row that fails to decode starts the counts again, and an error while recording is dropped so the loop goes on. `docket status` prints that row and says the loop is not running when its last pass is more than `domain.LOOP_STALE_MINUTES` (5) minutes old.

Still to come:

- Snooze quiets a task until an instant the owner names: the keyed MCP tool `snooze_task(id, request_key, minutes or until)` voids every pending reminder that would fire before it and plans exactly one in its place, keeping the kind of the last one it replaced. The delay is 5 to 1440 minutes from now, whether it arrives as `minutes` or as an instant in the deadline's `{date, time, time_zone}` shape; the deadline, the work time and the state never move, no audit row is written, and there is no `DOCKET_SNOOZE_MINUTES` setting (Phase 4d).
- Before sending a reminder for a task with a calendar event, the engine reconciles it (Stage 9, see below).
- No quiet hours: reminders fire whenever they come due.

## Outbox for Hermes (MCP) (Stage 4, replaced)

There is no Discord hook and no shared Discord service. The app is exposed through MCP; Hermes sends messages through Discord. The app never contacts Discord and never pushes: it has no outbound network path for delivery.

- **Pull.** The loop keeps queuing `posts` and `digests` (it runs without a notifier). Hermes calls tools to list queued sends, claim, acknowledge as sent, report a failure (which releases the claim) and list problems and status.
- **Claim, then ack.** A claim uses the store's `claim_posts` and `claim_digest` with the existing 5-minute expiry: a claim never acknowledged expires and can be claimed again. The claim returns the retry key, so a re-issued claim carries the same key and Hermes can send once per key.
- **Titles are untrusted plain text** of at most 100 characters. Hermes must not render a title as markdown, a link or a mention.
- **Transport and trust.** MCP is served over local HTTP on 127.0.0.1 only, authenticated with a token held in the Keychain (through `docket.keychain`), in addition to or instead of stdio (decided in its phase). Only Hermes calls the write and acknowledge tools; owner identity is Hermes's concern, and the app cannot verify who Hermes's user is.
- **Calls are keyed and idempotent.** A repeated acknowledge or write answers the same result and changes nothing more.
- **Hermes down:** posts stay queued, claims expire and are re-issued, and `docket status` and the problems tool show queued sends and open problems.

## Calendar sync (Stages 7 to 9)

- **Write path:** creating a task with a deadline or a work time, or changing either or the title, queues one write per event to the Tasks calendar. Each event id is stored with its kind, so a retry updates the event instead of making a second one. Done keeps the events and puts "Done: " in front of their titles; Cancel deletes them. A task with neither a deadline nor a work time never becomes an event.
- **What an event is:** a deadline becomes a due-date event at the deadline with an alert. A planned work time becomes a timed event from its start for its length. The app never adds a work time on its own.
- **Read path:** `list_events` and `check_availability` read live from every connected calendar: Google (each account in settings), iCloud through the EventKit helper, Outlook through Microsoft Graph. A backend that fails is named in the answer, never silently left out.
- **EventKit helper:** a small read-only command-line program on the Mac that prints events for a range as JSON. It never writes. It carries its own embedded Info.plist with the calendar usage text, and the Calendars permission is granted once by running `docket eventkit-setup` from Terminal. Under launchd a missing permission can make the first EventKit call wait forever on a prompt that cannot show, so the app always runs the helper with a timeout and reports a timeout as a failed backend.
- **Reconcile before reminding:** before a reminder for a task with an event, fetch the event. If it moved or was deleted, hold the reminder and hold the item for Hermes to read ("Keep the deadline", "Use the calendar's time", "Cancel the task"). A check every 20 minutes flags mismatches too. The app never edits a task from a calendar change on its own.
- **Calendar down or token expired:** the task and its reminders are unaffected; writes stay queued and an alert is posted.
- **Calendar alerts are a convenience.** The reminders Hermes sends are the real system, because a calendar cannot ask whether you finished.

## MCP tools for Hermes

Hermes, the only client of these tools, uses a local HTTP endpoint with a Keychain token (see the outbox section). `docket mcp serve` on stdio stays in the code unchanged and has no client today; removing it is a later decision. Read tools carry `readOnlyHint: true`; every tool declares an output schema.

- **Results** are typed pydantic models, so each output schema names every field. Each deadline carries its UTC instant (`at`) and its `date`, `time` (null when none was given) and `time_zone` in its own zone, the shape the write tools take, so Hermes never converts zones.
- **Parameters** are plain strings that docket checks itself, refusing with a constant code, so the SDK never echoes a bad value in an enum message. The one exception is a wrong JSON type, such as a number for `status`: the SDK's own validation message answers it and may quote the value back to the caller, never to a log.
- **Decisions** (status rules, cursor, paging) live in `docket.reads`; `docket.mcp_server.server` only builds results from them, and the write tools will call `docket.core`.
- **One store per call.** The SDK runs a plain tool on a worker thread, and a SQLite connection belongs to the thread that opened it.
- **Silent.** The server logs at `CRITICAL`, so no exception text, title or path reaches stderr, and stdout carries only the protocol. The command needs `DOCKET_TIME_ZONE` and reads no secret. The SDK loads only for `docket mcp serve`.

| Tool | Kind | Notes |
| --- | --- | --- |
| `list_tasks(status, after)` | read | `open`, `in_progress`, `done`, `cancelled` by state; `due` is open or in progress with a deadline later today in `DOCKET_TIME_ZONE`, `overdue` one whose deadline has passed. 50 a page in id order; `next_after` is the next call's `after` |
| `get_task(id)` | read | The task with its sent and pending reminders (kind, fire time, sent time), never voided ones. The linked event joins it in Stage 7 |
| `create_task(title, request_key, deadline)` | write (6d) | An approved task, source `agent` (Hermes). `deadline` is null or `{date, time, time_zone}` (`time` null for 17:00) |
| `complete_task(id, request_key)` | write (6d) | Same path as `docket tasks done`; a done task is no change |
| `cancel_task(id, request_key)` | write (6d) | Same path as Cancel; a cancelled task is no change |
| `change_deadline(id, deadline, request_key)` | write (6e) | `deadline` required, null removes it; voids and replans reminders; the calendar update is queued from Stage 7 |
| `plan_work_time(id, start, minutes, request_key)` | write (6e) | Sets or moves the planned work time: `start` is `{date, time, time_zone}` with `time` required, `minutes` 5 to 720 and required, ending by midnight and the deadline. Clearing stays the owner's command. Hermes picks the time with `check_availability` (Stage 8) first |
| `snooze_task(id, request_key, minutes, until)` | write (Phase 4d) | Keyed; exactly one of minutes and until; quiets the task's reminders until then and moves no deadline |
| Outbox tools: list queued sends, claim, acknowledge sent, report failed, list problems and status | read and write (Stage 4, replaced) | Hermes only; see the outbox section. Names are set in their phases |
| `list_events(range)` | read (Stage 8) | Across every connected calendar |
| `check_availability(range)` | read (Stage 8) | Free and busy across every calendar |
| `list_proposals` | read (Stage 10) | Pending proposals with their source and evidence |
| `approve(id, request_key)` | write (Stage 10) | Keyed; makes a proposal a task. The one approval path through MCP: Hermes relays the owner's decision, and the app cannot verify who Hermes's user is |

No tool edits a task without a keyed call, and `approve` is the one keyed approval path, Hermes-relayed. A tool returns refusals as a constant code (`invalid_status`, `invalid_cursor`, `unknown_task`, and for writes `invalid_deadline`, `invalid_work`, `invalid_title`, `invalid_key`, `key_reused`, `task_ended` and `work_after_deadline`), never echoing its input.

**Writes (6d).** `docket.writes` (critical) turns each write into one keyed `docket.core` call: `create_task_once`, `change_state_once` for complete and cancel, or `edit_task_once` for the 6e edits. The `request_key` (chosen by the caller, Hermes) is kept in `request_keys` with the request, including the tool name, so the same key and arguments answer the same task with `changed` false and write nothing, even after the owner reopens it; the same key with other arguments is `key_reused`. A refused write keeps no key. Each write answers the task, as `get_task`'s task fields, plus `changed`.

**Trust boundary.** Hermes relays the owner's decision, and the app cannot verify who Hermes's user is: the Keychain token (`client.hermes`) shows the caller is Hermes, not who its user is. Every write through MCP is recorded with source `agent` (that actor is Hermes) and the request key, and `docket audit` lists them.

## Service runtime (Stage 5)

`docket run` runs the API, the reminder loop and the calendar queue in one process, as a launchd LaunchAgent with `RunAtLoad` and `KeepAlive`, like the email service. The Mac never sleeps. `docket status` shows the last loop time, queued sends and open problems.

**`docket run` (Phase 5g).** `service.run_service(settings, *, notifier, say)` checks the home zone, then builds the API (`server.build_app`), and only then installs a SIGTERM and SIGINT handler that sets the loop's stop event. It serves with uvicorn in the main thread, which takes the signals, and, when a notifier is given, runs `run_loop` in a `docket-loop` thread with its own store and `DOCKET_DIGEST_TIME` (`HH:MM`, default 07:00). When the server stops, the loop is stopped and joined and the earlier handlers come back, so a signal ends the process with exit 0. uvicorn re-raises a caught signal once it has shut down, so without that handler SIGTERM would end the process at once (exit 143). A loop thread that ends on an error leaves the API serving, silently; `docket status` shows the stale pass. Until the outbox phases (Stage 4, replaced) no notifier exists: `docket run` serves the API and says reminders wait for Hermes; the planned change makes the loop run without a notifier. `docket serve` still runs the API alone.

## Failure handling

| Failure | Outcome |
| --- | --- |
| Hermes not pulling or not acknowledging | Posts stay queued; an unacknowledged claim expires after 5 minutes and is re-issued with the same retry key; local alert after 15 minutes (`docket status`) |
| Two loops, or a re-issued claim | Claims and retry keys stop a reminder from being sent twice |
| Calendar API down or token expired | Task and reminders unaffected; writes queued; alert |
| EventKit helper hangs or is refused | Timeout; iCloud named as a failed backend in the answer; alert pointing to `docket eventkit-setup` |
| Event moved or deleted | Reminder held; item held for Hermes to read |
| Restart or crash | Missed reminders sent as one status message per task |
| Daylight-saving change | Offsets from the stored instant; days in your zone |
| Duplicate create | Same key: same answer. Follow-up email in a known thread: the email service sends a link, not a task |
| An MCP call without the Keychain token | Refused, nothing recorded |

## Repository tooling and tests

- `docket_tools/` (reports, acceptance, spot checks) is repository-only and never part of the installed package; `scripts/` wraps it. `scripts/check.py` runs lint, format, the tests and two 100% line-and-branch gates: product `critical coverage` from `scripts/critical_modules.txt` and `tooling coverage` from `scripts/tooling_modules.txt`, over a 90% overall floor.
- `tests/support` holds the shared function-scoped `path` and `store` fixtures and one `refused(code, call)` helper.
- A phase's given tests are committed with its spec behind strict `xfail` markers, which the coder deletes, so `main` stays green.
- Byte and structure manifests (`tests/*_manifest.json`) still pin most product files and scripts from the 2n to 2q moves; Phase 6b retires them and keeps a pin on `docs/reviews/` only.
- Probes (`docs/verification/probe-*.py`) are given files frozen with their phase, excluded from ruff.

## Package layout

Built through Phase 6a, with planned modules marked by the stage that adds them.

```
docket/
  AGENTS.md, CLAUDE.md
  pyproject.toml
  docs/
  scripts/check.py, scripts/check_reports.py, scripts/accept.py, scripts/spot_check.py,
    scripts/progress.py, scripts/critical_modules.txt, scripts/tooling_modules.txt
  docket_tools/         reports.py, acceptance.py, spotcheck.py (repository-only)
  src/docket/
    config.py, clock.py, ids.py, keychain.py
    domain.py           closed lists and limits: states, sources, providers, reminder kinds
    parsing.py          strict date, time and zone parsing
    serialization.py    canonical JSON
    deadlines.py        time rules (critical)
    references.py       email reference text bounds and characters (critical)
    schema.py           migrations (critical)
    store.py            startup, transactions and records (critical)
    _store_tasks.py, _store_audit.py, _store_links.py, _store_keys.py,
    _store_reminders.py, _store_posts.py, _store_digests.py   each table's SQL (critical)
    core.py             create, change, end tasks; audit (critical)
    reminders.py        planning, sending, the digest and the loop (critical)
    notifier.py         the notifier contract and its fake
    views.py            CLI and notice text
    clients.py          API client tokens
    intake.py           the POST /tasks and /links rules (critical)
    web.py, server.py   the loopback API (critical)
    reads.py            what the read tools answer: status rules, cursor, paging (critical)
    writes.py           Hermes's writes as keyed core calls (critical, 6d)
    mcp_server/         server.py: thin tools over reads and writes (critical)
    cli.py              thin Typer commands
    service.py          docket run (Stage 5)
    calendar/           google.py, eventkit.py, graph.py, sync.py, reconcile.py (Stages 7 to 9)
  helpers/eventkit/     the read-only EventKit helper (Stage 8)
  tests/
```

Phase 5c adds `reminder_plan.py`, the pure planner that `reminders`, `core` and the store import (see the roadmap's Nov 21 remediation).

## Privacy and security boundary

- **No model, no email text.** The app holds titles, times, ids and links. A title that came from an email is plain text of at most 100 characters, treated as data: handed to Hermes as plain text, which must never render it as markdown, a link or a mention.
- **Network.** The app connects only to Google's OAuth and Calendar endpoints and, from its phase, Microsoft's sign-in and Graph; it has no outbound path to Discord. It listens only on 127.0.0.1 (the API and the MCP HTTP endpoint). The EventKit helper runs as a child process. No telemetry: the `mcp` SDK's OpenTelemetry API is a no-op because no OpenTelemetry SDK or exporter is installed, and a given test keeps it that way.
- **Calendar data out.** Only the approved title and times reach the Tasks calendar (the deadline event and, when a work time is planned, the timed work event), nothing else about a task. Calendar reads are never stored. Reads bring other events' titles and times into memory for one answer; they are not stored.
- **Least access.** Google: `calendar.app.created` writes only to the calendar the app made; `calendar.calendarlist.readonly` and `calendar.events.readonly` read. Microsoft Graph: `Calendars.ReadBasic`, personal accounts only, which leaves out event bodies. Both are to be confirmed in a spike before their phase.
- **Sign-in.** Every API client has its own Keychain token, and the token fixes which source it may claim. Hermes calls MCP over local HTTP with a Keychain token; only Hermes calls the write and acknowledge tools, and the app cannot verify who Hermes's user is.
- **Secrets** come only from the Keychain, never from settings, files or logs.
