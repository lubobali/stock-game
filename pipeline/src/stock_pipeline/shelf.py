"""Versions of checked tables in the game's database. One row says which version is live.

A shelf is a group of tables that go live together, or not at all. Every version stays under its
own name, a fingerprint of its rows. The game reads the live row first, so it never sees a mix.
"""

import hashlib
import json
from collections.abc import Callable, Iterable, Mapping, Sequence
from typing import Any, NamedTuple

import psycopg
from psycopg import sql
from psycopg.pq import TransactionStatus

from stock_pipeline.fingerprint import Tables


class Shelf(NamedTuple):
    """The columns of every table, the list of versions and the table with the live row."""

    columns: Mapping[str, tuple[str, ...]]
    versions: str
    live: str


class Live(NamedTuple):
    """The version that the game shows, and how often it was changed."""

    version: str | None
    changes: int


class GateError(Exception):
    """The new data stays out, and the game keeps what it has. It never shows a price."""


def name_of(shelf: Shelf, tables: Tables) -> str:
    """The same rows always give the same name, in any order."""
    content = hashlib.sha256()
    for name in shelf.columns:
        content.update(f"{name}\n".encode())
        for line in sorted(json.dumps(list(row), default=str) for row in tables[name]):
            content.update(f"{line}\n".encode())
    return content.hexdigest()


def live_on(connection: psycopg.Connection, shelf: Shelf, lock: str = "") -> Live:
    """`lock` is "UPDATE" to change it, or "SHARE" so that nobody else can change it now."""
    question = sql.SQL("SELECT version, changes FROM {}").format(_table(shelf.live))
    if lock:
        question += sql.SQL(" FOR ") + sql.SQL(lock)
    row = connection.execute(question).fetchone()
    if row is None:
        raise GateError("the database is not set up")
    return Live(*row)


def save(
    connection: psycopg.Connection,
    shelf: Shelf,
    tables: Tables,
    expected: Live,
    check: Callable[[Live], None],
) -> Live:
    """Save the tables as a version and make it live.

    `expected` is what was live when this job started: if it changed since then, this job is too
    late. `check` gets what is live now, and stops the change with a GateError.
    """
    if connection.info.transaction_status is not TransactionStatus.IDLE:
        raise GateError("another change is still open on this connection")
    version = name_of(shelf, tables)
    try:
        with connection.transaction():
            now = live_on(connection, shelf, "UPDATE")
            if now != expected:
                raise GateError("another job changed the live version")
            check(now)
            question = "INSERT INTO {} (version) VALUES (%s) ON CONFLICT DO NOTHING"
            into = sql.SQL(question).format(_table(shelf.versions))
            if connection.execute(into, [version]).rowcount:
                for name in shelf.columns:
                    copy_rows(connection, name, shelf, version, tables[name])
            saved = {name: read_rows(connection, name, shelf, version) for name in shelf.columns}
            if name_of(shelf, saved) != version:
                raise GateError("the saved rows are not the same as the checked rows")
            if now.version != version:
                change = "UPDATE {} SET version = %s, changes = changes + 1"
                connection.execute(sql.SQL(change).format(_table(shelf.live)), [version])
            return live_on(connection, shelf)
    except psycopg.Error as problem:
        # The message of the database can have a whole row in it, with the price.
        raise GateError(f"the database refused: {type(problem).__name__}") from None


def _table(name: str) -> sql.Identifier:
    return sql.Identifier("market", name)


def _columns(shelf: Shelf, name: str) -> sql.Composed:
    return sql.SQL(", ").join(map(sql.Identifier, shelf.columns[name]))


def copy_rows(
    connection: psycopg.Connection,
    name: str,
    shelf: Shelf,
    version: str,
    rows: Iterable[Sequence[Any]],
) -> None:
    question = sql.SQL("COPY {} (version, {}) FROM STDIN")
    question = question.format(_table(name), _columns(shelf, name))
    with connection.cursor() as cursor, cursor.copy(question) as copy:
        for row in rows:
            copy.write_row((version, *row))


def read_rows(
    connection: psycopg.Connection, name: str, shelf: Shelf, version: str | None
) -> list[tuple[Any, ...]]:
    question = sql.SQL("SELECT {} FROM {} WHERE version = %s")
    question = question.format(_columns(shelf, name), _table(name))
    return connection.execute(question, [version]).fetchall()
