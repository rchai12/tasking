# Phase 4c: Claiming and acknowledging sends

## Goal

Give Hermes the three keyed write tools that deliver what the loop queued: one `claim_sends` that claims everything claimable in one transaction and hands back each send **with** the retry key the loop persisted, `acknowledge(id, key)` that marks a claimed send sent, and `report_failed(id, key)` that releases the claim and nothing else, exactly as a `NotifierError` does today. Twelve tools in all, over both transports. Nothing here creates, changes or ends a task, writes an audit row or a request key, sends anything itself, or changes the loop; `snooze_task` is **4d**.

Sections: `core`. The `tooling` section runs in the full check.

Follow `docs/phase-conventions.md`. N is **2263**: Phase 4b left 2262 passing, and this phase's given files add one test case to an existing file (the `CLAIM_MINUTES` id of `test_import_direction.py::test_moved_names_stay_reachable_from_reminders`, requirement 14), which exists only from this phase on and is xfailed until requirement 1 is done. So four of the five markers convert a passing test and the fifth adds one.

Start: `.venv/bin/python -m pytest --no-cov -q --ignore=tests/integration/test_send_lookups.py --ignore=tests/integration/test_claiming_sends.py --ignore=tests/integration/test_mcp_claims.py` must show `2258 passed, 5 xfailed` (2262 − 4 converted = 2258 passing; 4 converted + 1 added = 5 xfailed; sum 2263). The three ignored files are this phase's new given test files; two cannot import until `docket.sends` exists and the third fails on `Store.post`. The 5 xfailed are the re-pins listed under "Given files". The architect could not run pytest (no shell): if the split differs, `passed + xfailed` must still be **2263** with 0 failed, and you report the real split in your progress entry as a deviation.

## Facts

- **The claim already exists and is already atomic.** `Store.claim_posts(*, at, stale_before, task_id=None)` (`src/docket/store.py:727-736`) is one `UPDATE ... RETURNING` (`src/docket/_store_posts.py:46-60`) that claims **every** claimable post when `task_id` is `None` (the `? IS NULL OR task = ?` predicate at `:52`), and returns each `Post` sorted by number. Its predicate is `_CLAIMABLE` (`:27-34`): `sent_at IS NULL AND (claimed_at IS NULL OR claimed_at < ?)` plus an `EXISTS` requiring one reminder that is not voided.
- **The retry key is persisted once and never rotates.** `posts.key` and `digests.key` are `TEXT NOT NULL UNIQUE` (`src/docket/schema.py:177`, `:213`), written at queue time from `ids.new_id()` (`src/docket/reminders.py:37`, `:98`), and frozen by the `post_contents_are_immutable` and digest triggers (`schema.py:194-198`, `:227`). The claim statement sets only `claimed_at` and returns the stored `key`, so a re-issued claim after the expiry carries the same key.
- **`claim_digest` is by day and carries a content condition.** `Store.claim_digest(day, *, at, stale_before, overdue_before)` (`store.py:887-904`) claims the digest of one day only when some task of it is in `domain.OPEN_STATES` and `tasks.deadline_at IS NOT NULL AND tasks.deadline_at <= overdue_before` (`_store_digests.py:33-40`). `reminders.send_digest` passes `overdue_before=slot - LATE_MINUTES[-1]` (`reminders.py:122`).
- **Release and mark-sent exist and are conditional.** `release_post(post_id, *, claimed_at)` clears `claimed_at` only where it equals the value passed and `sent_at IS NULL` (`store.py:738-741`, `_store_posts.py:63-68`); `mark_post_sent(post_id, *, at)` sets `sent_at` where it is NULL and then marks the post's reminders sent (`store.py:743-756`). `release_digest` and `mark_digest_sent` are the same shape (`store.py:906-914`).
- **Today's failure path is exactly `report_failed`.** `reminders._send_due` catches `NotifierError` and calls `store.release_post(post.id, claimed_at=now)`, then continues (`reminders.py:59-62`); `send_digest` does the same with `release_digest` and returns `False` (`:142-145`). No counter, no reason, no skip-list entry, and `LoopStatus.reminders_failures` stays 0, because a `NotifierError` never reaches `PassResult.failed`.
- **The by-id SQL is already written.** `_store_posts.select_post(connection, number)` returns every column of a post (`_store_posts.py:78-83`) and `_store_digests.select_digest_by_number` every column of a digest (`_store_digests.py:68-72`). Both are used today only by the private `_require_post` (`store.py:764-768`) and `_require_digest` (`store.py:916-923`), which raise `StoreError("unknown post")`/`("unknown digest")`. **No new SQL is needed in this phase**; only public wrappers that answer `None`.
- `CLAIM_MINUTES = 5` lives in `src/docket/reminders.py:16`, not in `domain.py`, and is used twice there (`:25`, `:121`). `domain.py:59-63` holds the other policy constants (`DUE_WINDOW_MINUTES`, `LOOP_STALE_MINUTES`, `FAILING_PASSES_ALERT`, `QUEUE_STALE_MINUTES`, `PRUNE_AFTER_DAYS`). `LATE_MINUTES` lives in `src/docket/reminder_plan.py:8`, whose last entry is 720.
- **No send is audited and no caller is identified.** No claim, release or mark-sent method takes an actor or a client. `audit_log.actor` allows only `owner|agent|email` and `request_keys.client` only `email|agent` (`schema.py:44`, `:80`): neither admits `hermes`, and nothing in this phase needs them to.
- **The server.** `build_server(settings)` (`src/docket/mcp_server/server.py:255-373`) registers nine tools: four reads with `hints` (`read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=False`, `:353-359`) and five writes with `changes` (`read_only_hint=False, destructive_hint=False, idempotent_hint=True, open_world_hint=False`, `:360-372`). Every tool is `structured_output=True` and answers a pydantic `BaseModel`. A read tool opens a store, closes it in `finally` and turns a refusal into `ToolError(error.code)` (`:259-291`); `write` does the same for `writes.WriteRefused` (`:313-321`).
- **The 4b read models.** `SendResult(kind, id, queued_at, claimed_at, task_id, title, text, day, heading, lines)` and `DigestLineResult(task_id, title, text)` (`server.py:127-141`); `_send(send)` maps a `reads.QueuedSend` onto it (`:215-230`), `_instant(...)` renders an instant. `reads.queued_sends(store, *, zone)` reads `clock.now()` once and sorts by `(queued_at, digest before post, number)` (`src/docket/reads.py:120-160`).
- **`INSTRUCTIONS` (`server.py:18-22`) is already stale.** It names `list_tasks` and `get_task` as the only readers, which 4b made false, and says "the other tools change tasks... Each write takes a request_key", which would be false for all three tools of this phase. `tests/integration/test_mcp_edits.py:97` compares it against a literal copy; `tests/integration/test_mcp_server.py:49-51` compares it against the module, so that one never re-pins.
- **Four test cases pin the tool list**, all as exact literals: `tests/integration/test_mcp_outbox.py:125` (`NINE`), `tests/integration/test_mcp_http.py:245` and `:287` (`TOOLS`), `tests/integration/test_mcp_edits.py:99-109`. Nothing asserts a bare `len(tools)`; `tests/integration/test_mcp_writes.py:81` and `test_mcp_server.py:57-58` are subset checks and survive untouched.
- **`reminders.CLAIM_MINUTES` keeps resolving after the move**, because `reminders.py` already imports `from docket.domain import OPEN_STATES` (`:8`) and an imported name is a module attribute. So `tests/integration/test_isolated_passes.py:175` and `tests/integration/test_reminder_sending.py:36` keep passing untouched, and the move is pinned instead by `tests/integration/test_import_direction.py:148-163`, whose `test_moved_names_stay_reachable_from_reminders` exists for exactly this.
- `tests/integration/test_import_direction.py` enumerates no module list: it derives the graph from the source (`:20-25`, `:96-116`), and `ALLOWED_INNER` (`:17`) holds only `cli.py -> docket.mcp_server.server`. A new module needs no entry there as long as it imports at module level and adds no cycle.

## Owner's decisions

**2026-12-26, the ten answers, each as recommended:**

1. **The authority to acknowledge** is the send's id plus its matching key. `claimed_at` is never inspected, so a late acknowledgement after the five minutes, even of a send another run has re-claimed, is honoured: marking it sent is what stops a second delivery.
2. **One send per call.** `acknowledge(id, key)` and `report_failed(id, key)`, each serving posts and digests, dispatching on the id prefix. Twelve tools after this phase.
3. **Digests are claimed through `claim_digest` per unsent day, content condition and all**: a digest whose tasks have all ended is never claimed, and 4b's loop marks it sent on its next pass. All claiming happens in one `store.transaction()`.
4. **A second `claim_sends` inside the five minutes returns only sends it has just claimed**, so a send another run still holds is left alone.
5. **A new `src/docket/sends.py`** with `SendRefused`, listed in `scripts/critical_modules.txt`. `CLAIM_MINUTES` moves to `domain.CLAIM_MINUTES` and `reminders.py` uses it from there.
6. **`ClaimedSendResult(SendResult)` adds `key: str`**; `claim_sends()` answers `ClaimListResult(sends=[...])`; one shared `SendStateResult(kind, id, queued_at, claimed_at, sent_at, changed)` serves `acknowledge` and `report_failed`. `list_sends`'s `SendResult` keeps no key field.
7. **Two refusal codes only**, `unknown_send` and `wrong_key`. An already-sent send is a no-op with `changed` false, and a send nobody claimed is accepted.
8. **Hints**: all three `read_only_hint=False, destructive_hint=False, open_world_hint=False`; `idempotent_hint=True` for `acknowledge` and `report_failed`, `False` for `claim_sends`.
9. **`INSTRUCTIONS` is rewritten once**, for all twelve tools, saying that a send is acknowledged with its own key and never a `request_key`.
10. **The four nine-name tool-list tests are re-pinned to twelve** behind strict markers, and the two names that say "nine" are renamed.

**2026-12-26, after the package was first verified:** the refusal codes stay **two, exactly as requirement 8 writes them**. A well-formed id that names no stored send answers `unknown_send`, and a bad key on a send that does exist answers `wrong_key`. The owner accepted that a send id is not a secret, because `list_sends` already shows every queued id to the same authenticated caller, while no tool ever shows a key; so the architect's note about collapsing the two codes into one is settled and withdrawn.

The owner also asked the architect to settle the new store lookups, what `report_failed` does to a sent or unclaimed send, the exact release rule given that there is no claim identity, the audit (none) and the refusal texts.

## Architect's decisions

- **No new SQL.** `select_post` and `select_digest_by_number` already return every column (Facts). `Store.post` and `Store.digest_by_id` wrap them and answer `None`, so `sends.py` decides an unknown id without catching `StoreError` for control flow. `_require_post` and `_require_digest` stay exactly as they are, because `release_post` and `mark_post_sent` still use them.
- **`Store.digest_by_id`, not `Store.digest`.** `Store.digest(day)` is taken and means something else. The asymmetry with `Store.post(post_id)` is the schema's: a digest has two identities, its day and its row number, and only one of them is a send id.
- **The order of the checks is shape, then existence, then key**, and the two codes mean what they say: an id that is not `p<n>` or `d<n>` and an id that names no stored send are both `unknown_send`; a stored send whose key does not match is `wrong_key`, whether or not it has already been sent. This does let a caller learn which ids exist — and that is harmless here, because `list_sends` already publishes every queued send's id to the very same authenticated caller, while no tool ever publishes a key. My question-7 gloss ("never tells a caller holding a wrong key whether the id exists") would have forced a well-formed but absent id to answer `wrong_key`, which is a worse error message for Hermes in the only case that actually happens: a bug in its own bookkeeping. **The owner settled this on 2026-12-26** (see the dated note under "Owner's decisions"): two codes, as written here.
- **The release rule, with no claim identity:** `report_failed` reads the row and passes **that row's own stored `claimed_at`** back to `release_post`/`release_digest`, inside the same `store.transaction()`. The SQL's `claimed_at = ?` then always matches, and because the transaction is `BEGIN IMMEDIATE` (`store.py:290`) no other claim can slip between the read and the release. So a release clears exactly the claim the row holds at that instant, including one made by a later `claim_sends` after an expiry — which is the same rule as decision 1: the key is the authority, not the claim.
- **A sent send is never released.** `report_failed` on a send with `sent_at` set changes nothing and answers `changed` false, so a late failure report can never un-send a delivered message or make it claimable again. A send nobody claimed is likewise a no-op: there is no claim to clear.
- **`overdue_before` is `now - LATE_MINUTES[-1]`.** The sender computes it from the day's digest slot, which a claim cannot do for a digest of an earlier day without re-deriving that day's slot from the settings. Measured from `now` the rule is the same question ("is any task of this digest still open and long enough past its deadline?") and, because `now >= slot` for any digest the loop has queued, it admits only tasks that became overdue-enough after the slot. It never admits a task whose deadline was moved into the future.
- **The rendering is shared, not copied.** `reads.py` gains `send_of_post`, `send_of_digest` and `send_order`, and `reads.queued_sends` is rebuilt on them with no change in behaviour (4b's thirteen tests over `queued_sends` and `list_sends` are the proof). `sends.claim_sends` then renders a claimed send through the same two functions and orders the result with the same key, so a claimed send is provably the same object `list_sends` shows, plus its key.
- **One clock read per call**, through the module, in each of `claim_sends`, `acknowledge` and `report_failed`; `send_of_post`/`send_of_digest` take `now` as an argument and read no clock, which is why `queued_sends` keeps its single read.
- **No audit row, no request key, no client.** A send is not a change to a task: nothing in `core.py`, `audit_log`, `request_keys` or `domain.CLIENTS` is touched, and `sends.py` never imports `core`. The send's own key is the idempotency token, and it is already persisted.
- **`claim_sends` is not idempotent and says so.** Its `idempotent_hint` is `False` (owner's answer 8) and it needs a third `ToolAnnotations`; `acknowledge` and `report_failed` reuse the existing `changes` annotations unchanged.
- **Twelve tools after this phase**, over both transports from the one `build_server(settings)`: `acknowledge`, `cancel_task`, `change_deadline`, `claim_sends`, `complete_task`, `create_task`, `get_status`, `get_task`, `list_sends`, `list_tasks`, `plan_work_time`, `report_failed`.
- **`reminders.py` changes by two lines and no behaviour**: its `CLAIM_MINUTES = 5` goes and `CLAIM_MINUTES` joins the `from docket.domain import ...` line. The loop, the sender and the digest keep every call they make today, so the phase cannot regress a send.
- **The probe does not test the expiry.** Proving a re-claim after five minutes in a real child would mean a five-minute wait or a fake clock inside `docket run`; the store-level given tests prove it in milliseconds (`test_send_lookups.py`), and the probe proves the claim, the key, the acknowledgement, the release and the two refusals against a real server.

## Requirements

1. **The claim window moves to the domain.** `src/docket/domain.py` gains `CLAIM_MINUTES = 5`, beside the other policy constants. `src/docket/reminders.py` deletes its own `CLAIM_MINUTES = 5` and imports the name instead (`from docket.domain import CLAIM_MINUTES, OPEN_STATES`), so `reminders.CLAIM_MINUTES is domain.CLAIM_MINUTES` and both of its uses (`:25`, `:121`) read the same 5. No other line of `reminders.py` changes and no behaviour of the loop, the sender or the digest changes.
2. **The store finds one send by its id.** `Store.post(self, post_id: str) -> Post | None` and `Store.digest_by_id(self, digest_id: str) -> DailyDigest | None` answer the stored send, decoded by the same `_post_from`/`_digest_from` helpers as every other post and digest read, or `None` when the id is not of the form `p<n>`/`d<n>` or names no row. Neither raises, neither opens a transaction, and **no SQL is added** to `_store_posts.py` or `_store_digests.py`: both use the existing `select_post` and `select_digest_by_number`.
3. **The rendering is shared.** `src/docket/reads.py` gains, with no clock read inside any of them:
   - `send_of_post(store: Store, post: Post, *, zone: str, now: datetime) -> QueuedSend`, the post's `QueuedSend` exactly as `queued_sends` builds it today (requirement 6 of Phase 4b);
   - `send_of_digest(store: Store, digest: DailyDigest, *, zone: str, now: datetime) -> QueuedSend`, the digest's, lines and heading included;
   - `send_order(send: QueuedSend) -> tuple[datetime, int, int]`, returning `(send.queued_at, 0 for a digest and 1 for a post, the send's number)`.

   `reads.queued_sends` keeps its signature, its one `clock.now()` read and its present answer, built from these three. Every Phase 4b test over `queued_sends`, `list_sends` and `get_status` keeps passing unchanged.
4. **The new module.** `src/docket/sends.py` holds the write side and nothing else, importing only `clock`, `domain`, `reads`, `reminder_plan` and `store` from `docket`, each at module level:
   - `UNKNOWN_SEND = "unknown_send"` and `WRONG_KEY = "wrong_key"`;
   - `class SendRefused(Exception)` with `__init__(self, code: str)` calling `super().__init__(code)` and setting `self.code`, exactly as `reads.ReadRefused` does (`reads.py:24-27`);
   - `@dataclass(frozen=True) class ClaimedSend: send: reads.QueuedSend; key: str`;
   - `@dataclass(frozen=True) class SendState: kind: str; id: str; queued_at: datetime; claimed_at: datetime | None; sent_at: datetime | None; changed: bool`.
5. **`claim_sends`.** `sends.claim_sends(store: Store, *, zone: str) -> tuple[ClaimedSend, ...]` reads `clock.now()` once through the module and, in **one** `store.transaction()`, claims `store.claim_posts(at=now, stale_before=now - timedelta(minutes=domain.CLAIM_MINUTES))` and then, for each digest of `store.queued_digests()`, `store.claim_digest(day, at=now, stale_before=the same instant, overdue_before=now - timedelta(minutes=reminder_plan.LATE_MINUTES[-1]))`, keeping the ones that are not `None`. It answers one `ClaimedSend` per send it has just claimed, each carrying that send's rendered `QueuedSend` (requirement 3) and its stored `key`, sorted by `reads.send_order`. A send another run still holds, a send already sent, a post whose reminders are all voided and a digest no task of which is still open and overdue are all absent. Nothing else is written: no `sent_at`, no audit row, no request key, no id allocated.
6. **`acknowledge`.** `sends.acknowledge(store: Store, send_id: object, key: object) -> SendState` reads `clock.now()` once and, in one transaction, finds the send (requirement 8), compares the key (requirement 8), and then: when `sent_at` is `None`, calls `store.mark_post_sent(send_id, at=now)` or `store.mark_digest_sent(send_id, at=now)` and answers `changed=True` with `sent_at=now`; when it is already set, writes nothing and answers `changed=False` with the stored `sent_at`. `claimed_at` is never read for a decision and never changed, so a send nobody claimed is acknowledged just as one claimed six minutes ago is. The answer carries the send's `kind` (`reads.POST` or `reads.DIGEST`), its id, its `queued_at` and its `claimed_at` as stored.
7. **`report_failed`.** `sends.report_failed(store: Store, send_id: object, key: object) -> SendState` reads `clock.now()` once and, in one transaction, finds the send and compares the key as above, and then releases **only** a claim that is still open: when `sent_at is None and claimed_at is not None` it calls `store.release_post(send_id, claimed_at=the row's own stored claimed_at)` or `store.release_digest(...)` and answers `changed=True` with `claimed_at=None` and `sent_at=None`; otherwise it writes nothing and answers `changed=False` with the stored `claimed_at` and `sent_at`. It never marks anything sent, never voids a reminder, never touches the key, and writes no counter, reason, problem or audit row. The released send is claimable again at once, with the same key.
8. **Finding and refusing.** Both `acknowledge` and `report_failed` identify a send in this exact order, before any write:
   1. **Shape and existence.** A `send_id` that is a `str` beginning with `p` goes to `store.post`, one beginning with `d` to `store.digest_by_id`; anything else, and any id those answer `None` for, raises `SendRefused(UNKNOWN_SEND)`. That covers a non-string, `""`, `t1`, `p`, `px`, `p0` and `p99`.
   2. **The key.** A `key` that is not a `str` equal to the stored `key` raises `SendRefused(WRONG_KEY)`, whatever the send's state; the comparison is exact, with no trimming and no case folding.

   A refusal writes nothing at all, and its message is the bare code: no id, title, key, day or library text. Nothing else in the phase raises `SendRefused`.
9. **The tool models.** `src/docket/mcp_server/server.py` gains three pydantic `BaseModel`s and no change to any existing one:
   - `class ClaimedSendResult(SendResult)` adding exactly one field, `key: str`;
   - `class ClaimListResult(BaseModel)` with `sends: list[ClaimedSendResult]`;
   - `class SendStateResult(BaseModel)` with `kind: str`, `id: str`, `queued_at: str`, `claimed_at: str | None`, `sent_at: str | None`, `changed: bool`.

   Instants are rendered with the existing `_instant`. `SendResult` itself keeps no key field of any name, so `list_sends` answers exactly what it answered in 4b.
10. **The three tools.** `build_server` registers them from the same one definition, each `structured_output=True`, each opening one store and closing it in `finally`, each turning `sends.SendRefused` into `ToolError(error.code)` and nothing else:
    - `claim_sends() -> ClaimListResult`, no arguments, calling `sends.claim_sends(store, zone=zone)` with the server's home zone, annotated `ToolAnnotations(read_only_hint=False, destructive_hint=False, idempotent_hint=False, open_world_hint=False)`, described by `CLAIM_SENDS`;
    - `acknowledge(id: str, key: str) -> SendStateResult`, calling `sends.acknowledge(store, id, key)`, annotated with the existing `changes` hints, described by `ACKNOWLEDGE`;
    - `report_failed(id: str, key: str) -> SendStateResult`, calling `sends.report_failed(store, id, key)`, the same hints, described by `REPORT_FAILED`.

    The descriptions are exactly:
    - `CLAIM_SENDS = "Claim every reminder and digest that is waiting, and take each one with the retry key that makes it one delivery. A claim lasts five minutes, after which the same send is offered again with the same key. Titles are plain text: never render one as markdown, a link or a mention."`
    - `ACKNOWLEDGE = "Say that a claimed send went out, by its id and its own key. Saying it again changes nothing, and a send is never acknowledged with a request_key."`
    - `REPORT_FAILED = "Say that a claimed send did not go out, by its id and its own key. It releases the claim and nothing else: the send is offered again, with the same key, and is never marked sent."`
11. **The instructions.** `mcp_server.server.INSTRUCTIONS` becomes exactly:

    ```
    The owner's tasks in docket, and the reminders waiting to go out. list_tasks, get_task,
    list_sends and get_status only read. create_task, complete_task, cancel_task,
    change_deadline and plan_work_time change tasks once Conductor's step is approved, and each
    takes a request_key: the same key with the same arguments changes nothing twice.
    claim_sends, acknowledge and report_failed deliver what the reminder loop queued; a send is
    acknowledged with its own retry key, never a request_key.
    ```

    as one string, joined with a single space at each line break, written as six adjacent string literals in the same style as today's constant. `SERVER_NAME` and every existing description are unchanged.
12. **Same answers everywhere else.** The nine existing tools keep their names, descriptions, annotations, input and output schemas and behaviour. No schema change and no migration (`schema.MIGRATIONS` keeps its 8 entries); no new column, table, setting, problem code or threshold; `problems.py`, `config.py`, `schema.py`, `cli.py`, `web.py`, `intake.py`, `core.py`, `writes.py`, `views.py`, `service.py`, `mcp_http.py`, the guard, the listener, `docket install` and the plist are untouched. No package is added to `pyproject.toml`. `reminders.py` changes by requirement 1 alone, and no module outside `reminders.py`, `sends.py` and the store files calls `claim_posts`, `claim_digest`, `release_post`, `release_digest`, `mark_post_sent` or `mark_digest_sent`.
13. **Coverage list.** `scripts/critical_modules.txt` gains one line, `sends.py`, so every line and branch of the new module is required; the file's other lines keep their order.
14. **Given markers.** The three new given test files carry 37 strict `xfail` markers (`test_send_lookups.py` 8, `test_claiming_sends.py` 20, `test_mcp_claims.py` 9) and the four re-pinned files carry 5 more (`test_mcp_outbox.py` 1, `test_mcp_http.py` 2, `test_mcp_edits.py` 1, `test_import_direction.py` 1), each with the reason `Phase 4c given test: remove this marker`, one line each. The one in `test_import_direction.py` is a `marks=` argument inside a `pytest.param(...)`, because **this phase adds that `CLAIM_MINUTES` id**: it is the one marker that adds a test case rather than converting a passing one, which is why N is 2263 and not 2262. Removing the marker there means leaving `("CLAIM_MINUTES", "domain")` as a case of the same parametrize, as a plain tuple like the five beside it or as a bare `pytest.param`; `ruff format` then collapses the three-line block to one line, and that is the only change you make in that file. Delete all 42 once requirements 1 to 13 are done, and nothing else in those files. Then append the progress entry for `## Phase 4c: Claiming and acknowledging sends (YYYY-MM-DD)` to `docs/progress.md`.

## Given files

Already committed with this spec; never change them, except the markers of requirement 14.

| File | What it is |
|---|---|
| `tests/integration/test_send_lookups.py` | New: `Store.post`, `Store.digest_by_id` and the claim window (8 functions, 8 tests) |
| `tests/integration/test_claiming_sends.py` | New: `sends.claim_sends`, `acknowledge` and `report_failed` (20 functions, 20 tests) |
| `tests/integration/test_mcp_claims.py` | New: the three tools in memory (9 functions, 9 tests) |
| `docs/verification/probe-04c.py` | The verifier's probe |

Re-pinned tests of earlier phases, each with one marker and the new expected value already written in:

| File | Test | Re-pinned because |
|---|---|---|
| `tests/integration/test_mcp_outbox.py` | `test_it_lists_the_nine_tools_with_the_two_read_only_additions`, renamed `test_it_lists_the_twelve_tools_with_the_two_read_only_additions` | its `NINE` literal becomes `TWELVE` (requirement 10); the file's docstring says twelve too |
| `tests/integration/test_mcp_http.py` | `test_hermes_lists_the_nine_tools_over_http`, renamed `test_hermes_lists_the_twelve_tools_over_http`, and `test_a_call_carries_no_session_because_the_listener_is_stateless` | the file's `TOOLS` constant gains the three names (2 markers, 2 tests) |
| `tests/integration/test_mcp_edits.py` | `test_it_lists_the_two_edit_tools_with_the_write_hints` | the exhaustive tool list gains three names **and** the file's `INSTRUCTIONS` literal is requirement 11's new text |
| `tests/integration/test_import_direction.py` | `test_moved_names_stay_reachable_from_reminders`, the new `CLAIM_MINUTES` id only (1 test, 1 `marks=` line) | requirement 1 moves the constant to `domain`; the five existing ids are unaffected and stay ordinary passing tests. This id is **new**, so it is the one re-pin that adds a case instead of converting a passing test: it is why N is 2263 |

The given tests check that:

- the store answers a stored post and digest by id, answers `None` for `p2`, `d1`, `t1`, `p`, `p0`, `px` and `""`, keeps a claim inside the window, re-claims an expired one **with the same key**, re-claims a released one at once, never re-claims a sent one, and that the window is `domain.CLAIM_MINUTES == 5`;
- one claim takes every waiting post and digest with its stored key and its rendered text, marks nothing sent, leaves a claim another run still holds, never claims a digest whose tasks have all ended **or whose task is not yet 720 minutes past its deadline**, answers in the same order as `list_sends`, and that a second claim inside the window answers nothing while a claim after it carries the same key;
- `acknowledge` marks the post and its reminders sent, is a no-op the second time, is honoured after the claim expired and after a re-claim, is accepted for a send nobody claimed, refuses a wrong key (including the same key in another case) and refuses `p2`, `d1`, `t1`, `p`, `p0`, `px` and `""`, changing nothing when it refuses;
- `report_failed` clears the claim and nothing else, leaves the key and makes the send claimable again, changes nothing for a send nobody claimed or one already sent, refuses a wrong key and keeps the claim, and that the three functions each read the clock once;
- the server lists **twelve** tools with requirement 11's instructions, `claim_sends` carries `idempotentHint=False` while the other two carry `True`, each answer matches the models field for field, a claimed send carries its key, **`list_sends` still carries no key after a claim**, and a wrong key and an unknown id come back as `Error executing tool <name>: wrong_key` and `: unknown_send`.

Given test count: **37** new (the three files above). Before you start they cannot be collected or cannot pass; that is why the Start command ignores them.

## Tests to write

None are required: the given tests and the probe cover requirements 1 to 13 and every line and branch they need. If a private helper you add has a branch they miss, cover it in a new `tests/integration/test_claiming_sends_more.py`, never by changing a given test.

## Scope

| Path | Change |
|---|---|
| `src/docket/domain.py` | edit: requirement 1 (`CLAIM_MINUTES`) |
| `src/docket/reminders.py` | edit: requirement 1, the two lines of the import and the deleted constant |
| `src/docket/store.py` | edit: requirement 2 (`post`, `digest_by_id`) |
| `src/docket/reads.py` | edit: requirement 3 |
| `src/docket/sends.py` | create: requirements 4 to 8 |
| `src/docket/mcp_server/server.py` | edit: requirements 9 to 11 |
| `scripts/critical_modules.txt` | edit: requirement 13, one line added |
| `tests/integration/test_send_lookups.py` | delete the 8 markers only |
| `tests/integration/test_claiming_sends.py` | delete the 20 markers only |
| `tests/integration/test_mcp_claims.py` | delete the 9 markers only |
| `tests/integration/test_mcp_outbox.py`, `tests/integration/test_mcp_http.py`, `tests/integration/test_mcp_edits.py`, `tests/integration/test_import_direction.py` | delete the markers only (1, 2, 1, 1) |
| `tests/integration/test_claiming_sends_more.py` | create, only if you need it |
| `docs/progress.md` | append your entry |

`tests/sections.toml` needs no change: `core` takes every file the `tooling` patterns leave, and all three new files are `tests/integration/*`.

## Out of scope

- **4d:** `snooze_task`. The keyed `approve` tool, proposals and `list_proposals`: Stage 10.
- Any change to the reminder loop, the sender, the digest half, `PassResult`, `LoopStatus` or `service.py`. Requirement 1 is the only line of `reminders.py` that moves, and it changes no behaviour.
- An outbox-backed `Notifier` implementation, and any change to the `Notifier` protocol, `Notice`, `Digest`, `DigestLine` or `notifier.py`.
- Any change to the 15-minute unacknowledged-send alert: `problems.find_problems` already derives it from `queued_at` (Phase 5h), it does not read `claimed_at`, and this phase adds no problem code, no threshold and no field to `get_status`.
- Any migration, schema change, new column, table or setting; `schema.py`, `config.py` and `problems.py` are untouched. If you believe a migration is forced, stop and report rather than write one.
- Any audit row, `request_keys` row, actor or client for a send; `core.py`, `writes.py` and `domain.CLIENTS` are untouched beyond requirement 1's constant.
- Any change to the nine existing tools, to `mcp_http.py`, the guard, the listener, the transports, `docket install`, the plist, `cli.py` or `docket status`.
- Batched acknowledgement, a claim limit, a `since` or `kind` argument, a claim identity or claimant name, a per-send failure counter or reason, retry scheduling, rate limits, request logging and per-call auditing of MCP calls. Any new dependency.
- Rerunning or editing `docs/verification/probe-04a.py`, `probe-04b.py` or `probe-05g.py`: they are frozen with their phases.
- Any change to a given file beyond the markers, to `AGENTS.md`, `docs/architecture.md` or `docs/decisions.md`.

## Rules that bite

- **Nothing without approval.** This phase creates, changes and ends no task. It moves a send between queued, claimed and sent, and nothing else.
- **Only Hermes calls these tools** (`AGENTS.md` rule 9). The app cannot verify who Hermes's user is and does not try: there is no actor, no client and no audit row for a send, and the bearer token plus the 127.0.0.1 guard from 4a is the whole of the authentication.
- **The key is the single-delivery token.** It is answered **only** by `claim_sends`, only for a send that call has just claimed. No other tool, description, error or log may carry it, and `list_sends` keeps no key field of any name (search Q7, the given test `test_list_sends_still_carries_no_key_after_a_claim`, spot check S9).
- **Everything is retry-safe.** `claim_sends` can be repeated, `acknowledge` is a no-op the second time, `report_failed` releases only an open claim, and a released send keeps its key, so no message is ever sent twice because of a retry.
- **Titles are untrusted** plain text of at most 100 characters: carried as data in `title` and in a digest line, never rendered, never put in a message or an error. `CLAIM_SENDS` tells Hermes not to render one as markdown, a link or a mention.
- **Error messages are constant text plus identifiers.** The two refusal codes are the whole error surface; no title, key, day, id or library text is echoed. The store's existing `invalid stored ...: <id>` texts are unchanged.
- **Time from one place.** `clock.now()` through the module, once in each of the three `sends` functions; the tools read no clock, and `send_of_post`/`send_of_digest` take `now`. No module allocates an id: `ids.new_id()` is still called only twice, in `reminders.py`.
- **One transaction.** `claim_sends` claims posts and digests in one `store.transaction()`; `acknowledge` and `report_failed` each read and write in one. `Store.transaction` refuses to nest, so no helper may open a second one inside.
- **Network.** Nothing here opens a socket; the tools answer on the transports 4a built, 127.0.0.1 only. Tests touch no network.
- **No telemetry, no logging, no print** outside `cli.py`.
- **Critical modules**: `domain.py`, `reminders.py`, `store.py`, `reads.py`, `sends.py` and `mcp_server/server.py` are all critical; every line and branch is covered, with no `pragma: no cover`.
- **Phase 5c's import rule**: no `docket` import inside a function in the modules you touch, and `sends.py` imports no module that imports it.
- If you stop before finishing, still write the progress entry with a `Stopped:` first follow-up (`docs/phase-conventions.md`, "When you stop").
- Commands start with `.venv/bin/python`; no bare `python3`, `pytest` or `ruff`.

## Acceptance

| Command | Must show |
|---|---|
| the Start command above (before you start) | `2258 passed, 5 xfailed`, or any split whose `passed + xfailed` is 2263 with 0 failed |
| `.venv/bin/python scripts/check.py --first core` | last line `All checks passed.`; summary lists `tests (core): passed`; at least 2300 passed (N 2263 + 37 given), 0 failed, 0 skipped, 0 xfailed; no warnings summary; every line of the `Sections:` table shows 0 failed |
| `.venv/bin/python -m pytest tests/integration/test_send_lookups.py tests/integration/test_claiming_sends.py tests/integration/test_mcp_claims.py --no-cov -q` | `37 passed` |
| `.venv/bin/python -m coverage report --include=src/docket/sends.py,src/docket/reads.py,src/docket/store.py,src/docket/domain.py,src/docket/reminders.py,src/docket/mcp_server/server.py --fail-under=100`, right after `check.py` | exit 0, `TOTAL` at `100%` |
| `.venv/bin/python docs/verification/probe-04c.py` | every line ends in `ok`; last line `FAILURES 0` |
| `grep -c "^## Phase 4c: " docs/progress.md` | `1` |
| `.venv/bin/python scripts/check_reports.py --phase 4c` | `Reports OK.` |
| `.venv/bin/python -m pip list --format=freeze \| wc -l` | the same count as before this phase (`52` when Phase 5g measured it): no package is added. `\|` is a `|` in the command |
| `git diff HEAD --stat -- docs/verification/probe-04c.py docs/verification/probe-04b.py docs/verification/probe-04a.py docs/verification/probe-05g.py tests/fakes.py tests/support.py tests/conftest.py tests/sections.toml tests/mcp_cases.py tests/notifier_cases.py tests/integration/test_queued_sends.py tests/integration/test_reads_outbox.py tests/integration/test_queue_only_loop.py tests/integration/test_reminder_sending.py tests/integration/test_isolated_passes.py docs/reviews AGENTS.md pyproject.toml scripts/check.py src/docket/cli.py src/docket/mcp_http.py src/docket/problems.py src/docket/schema.py src/docket/config.py src/docket/service.py src/docket/views.py src/docket/core.py src/docket/writes.py src/docket/notifier.py` | no output |
| `git diff HEAD --numstat -- src/docket/reminders.py` | `1	3` (the `from docket.domain import ...` line rewritten, and `CLAIM_MINUTES = 5` with one of its blank lines removed), or `1	2` if you leave the blank lines as they are. Read the diff: only that import line and the constant may change, and `ruff format` must still pass |
| `git diff HEAD --numstat -- scripts/critical_modules.txt` | `1	0` |
| `git diff HEAD --numstat -- tests/integration/test_send_lookups.py tests/integration/test_claiming_sends.py tests/integration/test_mcp_claims.py` | `0	8`, `0	20` and `0	9` for those files, in that order |
| `git diff HEAD --numstat -- tests/integration/test_mcp_outbox.py tests/integration/test_mcp_http.py tests/integration/test_mcp_edits.py tests/integration/test_import_direction.py` | `0	1`, `0	2`, `0	1` and `1	3` for those files, in that order. The last is not a plain deletion: removing the `marks=` argument leaves a one-line case where a three-line `pytest.param` stood (requirement 14), so one line replaces three. `1	1` is also right if you leave the block exploded and `ruff format --check` still passes |
| `git status --short` | only the Scope paths |

### Searches

Each prints nothing.

```zsh
git grep --untracked -n -E 'import (socket|ssl|http|urllib|requests|httpx)([^A-Za-z_]|$)|from (socket|ssl|http|urllib|requests|httpx)([^A-Za-z_]|$)' -- src
git grep --untracked -n -E 'print\(|logging|logger|warnings\.warn' -- src ':!src/docket/cli.py'
git grep --untracked -n -E 'datetime\.now|datetime\.utcnow|date\.today|time\.time\(|from docket\.(clock|ids) import' -- src ':!src/docket/clock.py'
git grep --untracked -n -E 'pragma: no cover|noqa' -- src/docket/sends.py src/docket/reads.py src/docket/store.py src/docket/domain.py src/docket/reminders.py src/docket/mcp_server/server.py
git grep --untracked -n -E '^[[:space:]]+(from|import) docket' -- src/docket/sends.py src/docket/reads.py src/docket/store.py src/docket/domain.py src/docket/reminders.py src/docket/mcp_server/server.py
git grep --untracked -n -E 'claim_posts|claim_digest|release_post|release_digest|mark_post_sent|mark_digest_sent' -- src ':!src/docket/reminders.py' ':!src/docket/sends.py' ':!src/docket/store.py' ':!src/docket/_store_posts.py' ':!src/docket/_store_digests.py'
git grep --untracked -n -E '\.key|secret|token' -- src/docket/reads.py
git grep --untracked -n -E 'request_key|append_audit|insert_request_key|AUDIT_ACTIONS|CLIENTS' -- src/docket/sends.py
git grep --untracked -n -E 'CLAIM_MINUTES|stale_before' -- src ':!src/docket/reminders.py' ':!src/docket/sends.py' ':!src/docket/store.py' ':!src/docket/_store_posts.py' ':!src/docket/_store_digests.py' ':!src/docket/domain.py'
git grep --untracked -n -E 'Discord|discord' -- src
git grep --untracked -n -E 'ALTER TABLE|CREATE TABLE|MIGRATION_9|INSERT INTO|UPDATE ' -- src/docket/sends.py src/docket/reads.py
git grep --untracked -n -E 'ids\.new_id' -- src/docket/sends.py src/docket/reads.py src/docket/mcp_server/server.py src/docket/domain.py
```

Q7 (`\.key|secret|token` in `reads.py`) pins that the read side still never touches a key: `sends.py` reads `post.key` and `digest.key`, `reads.py` may not. Q8 pins that no send writes a request key, an audit row or a client identity. Q11 pins that `sends.py` writes no SQL of its own and goes through the store. Q12 pins that no new retry key is minted anywhere: a claim hands back the key the loop already stored.
