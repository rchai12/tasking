"""Ordinary prune_runs SQL. The caller owns the connection and the transaction."""

import sqlite3


def save_run(connection: sqlite3.Connection, day: str, at: str, links: int, keys: int) -> None:
    connection.execute(
        "INSERT INTO prune_runs (day, at, links, keys) VALUES (?, ?, ?, ?) "
        "ON CONFLICT (day) DO UPDATE SET at = excluded.at, "
        "links = prune_runs.links + excluded.links, keys = prune_runs.keys + excluded.keys",
        (day, at, links, keys),
    )


def select_run(connection: sqlite3.Connection, day: str) -> sqlite3.Row | None:
    return connection.execute(
        "SELECT day, at, links, keys FROM prune_runs WHERE day = ?",
        (day,),
    ).fetchone()
