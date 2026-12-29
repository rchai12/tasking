"""Calendar queue and link SQL. The caller owns the connection and the transaction."""

import sqlite3


def insert_queue(
    connection: sqlite3.Connection,
    task: int,
    kind: str,
    action: str,
    event_id: str,
    title: str | None,
    zone: str | None,
    day: str | None,
    start_at: str | None,
    end_at: str | None,
    queued_at: str,
    next_try_at: str,
) -> sqlite3.Cursor:
    return connection.execute(
        "INSERT INTO calendar_queue "
        "(task, kind, action, event_id, title, zone, day, start_at, end_at, "
        "attempts, queued_at, next_try_at, claimed_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?, NULL)",
        (task, kind, action, event_id, title, zone, day, start_at, end_at, queued_at, next_try_at),
    )


def update_queue(
    connection: sqlite3.Connection,
    number: int,
    action: str,
    title: str | None,
    zone: str | None,
    day: str | None,
    start_at: str | None,
    end_at: str | None,
    next_try_at: str,
) -> None:
    connection.execute(
        "UPDATE calendar_queue SET action = ?, title = ?, zone = ?, day = ?, "
        "start_at = ?, end_at = ?, attempts = 0, next_try_at = ?, claimed_at = NULL "
        "WHERE number = ?",
        (action, title, zone, day, start_at, end_at, next_try_at, number),
    )


def select_queue_by_task_kind(
    connection: sqlite3.Connection, task: int, kind: str
) -> sqlite3.Row | None:
    return connection.execute(
        "SELECT number, event_id, queued_at FROM calendar_queue WHERE task = ? AND kind = ?",
        (task, kind),
    ).fetchone()


def select_queue_by_number(connection: sqlite3.Connection, number: int) -> sqlite3.Row | None:
    return connection.execute(
        "SELECT number, task, kind, action, event_id, title, zone, day, start_at, end_at, "
        "attempts, queued_at, next_try_at, claimed_at FROM calendar_queue WHERE number = ?",
        (number,),
    ).fetchone()


def select_queue_all(connection: sqlite3.Connection) -> list[sqlite3.Row]:
    return connection.execute(
        "SELECT number, task, kind, action, event_id, title, zone, day, start_at, end_at, "
        "attempts, queued_at, next_try_at, claimed_at FROM calendar_queue ORDER BY number"
    ).fetchall()


def select_queue_for_task(connection: sqlite3.Connection, task: int | None) -> list[sqlite3.Row]:
    return connection.execute(
        "SELECT number, task, kind, action, event_id, title, zone, day, start_at, end_at, "
        "attempts, queued_at, next_try_at, claimed_at FROM calendar_queue "
        "WHERE task = ? ORDER BY number",
        (task,),
    ).fetchall()


def claim_queue(connection: sqlite3.Connection, at: str, stale_before: str) -> list[sqlite3.Row]:
    return connection.execute(
        "UPDATE calendar_queue SET claimed_at = ? "
        "WHERE next_try_at <= ? AND (claimed_at IS NULL OR claimed_at < ?) "
        "RETURNING number, task, kind, action, event_id, title, zone, day, start_at, end_at, "
        "attempts, queued_at, next_try_at, claimed_at",
        (at, at, stale_before),
    ).fetchall()


def fail_queue(
    connection: sqlite3.Connection, number: int, claimed_at: str | None, next_try_at: str
) -> sqlite3.Cursor:
    return connection.execute(
        "UPDATE calendar_queue SET claimed_at = NULL, attempts = attempts + 1, "
        "next_try_at = ? WHERE number = ? AND claimed_at IS ?",
        (next_try_at, number, claimed_at),
    )


def delete_queue(connection: sqlite3.Connection, number: int) -> None:
    connection.execute("DELETE FROM calendar_queue WHERE number = ?", (number,))


def select_links(connection: sqlite3.Connection, task: int | None) -> list[sqlite3.Row]:
    return connection.execute(
        "SELECT task, kind, event_id, calendar_id, title, zone, day, start_at, end_at, "
        "written_at FROM calendar_links WHERE task = ? ORDER BY kind",
        (task,),
    ).fetchall()


def upsert_link(
    connection: sqlite3.Connection,
    task: int,
    kind: str,
    event_id: str,
    calendar_id: str,
    title: str,
    zone: str,
    day: str | None,
    start_at: str | None,
    end_at: str | None,
    written_at: str,
) -> None:
    connection.execute(
        "INSERT INTO calendar_links "
        "(task, kind, event_id, calendar_id, title, zone, day, start_at, end_at, written_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
        "ON CONFLICT (task, kind) DO UPDATE SET "
        "event_id = excluded.event_id, calendar_id = excluded.calendar_id, "
        "title = excluded.title, zone = excluded.zone, day = excluded.day, "
        "start_at = excluded.start_at, end_at = excluded.end_at, "
        "written_at = excluded.written_at",
        (task, kind, event_id, calendar_id, title, zone, day, start_at, end_at, written_at),
    )


def delete_link(connection: sqlite3.Connection, task: int, kind: str) -> None:
    connection.execute("DELETE FROM calendar_links WHERE task = ? AND kind = ?", (task, kind))
