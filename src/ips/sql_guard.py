"""Guarded, read-only SQL.

Lineage filters arrive as text from outside, so they are never trusted. Three layers:
1. the text is parsed, and only one SELECT over known tables is accepted;
2. the database is opened read-only;
3. SQLite itself is told to refuse everything except reading known tables.
"""
import sqlite3
import time
from pathlib import Path

import sqlglot
from sqlglot import exp
from sqlglot.errors import SqlglotError

MAX_ROWS = 200_000
TIMEOUT_SECONDS = 5.0
FUNCTIONS = frozenset({
    "abs", "avg", "coalesce", "count", "date", "glob", "instr", "length", "like", "lower",
    "ltrim", "max", "min", "replace", "round", "rtrim", "strftime", "substr", "sum",
    "trim", "upper",
})


class QueryRejected(ValueError):
    """The query is unsafe, broken or too expensive, so it was not used."""


def _parse_one(sql: str) -> exp.Expression:
    try:
        statements = sqlglot.parse(sql, read="sqlite")
    except SqlglotError as error:
        raise QueryRejected(f"cannot read the SQL: {error}") from error
    if len(statements) != 1 or statements[0] is None:
        raise QueryRejected("exactly one statement is allowed")
    return statements[0]


def condition(text: str) -> str:
    """Accept text only if it is one true/false expression, and return it rewritten."""
    # The new lines stop a "--" comment in the text from swallowing the closing bracket.
    statement = _parse_one(f"SELECT 1 WHERE (\n{text}\n)")
    parts = {name for name, value in statement.args.items() if value}
    where = statement.args.get("where")
    if (not isinstance(statement, exp.Select) or parts != {"expressions", "where"}
            or not isinstance(where.this, exp.Paren)):
        raise QueryRejected("the filter must be a single condition")
    return where.this.this.sql(dialect="sqlite", comments=False)


def check(sql: str, tables: set[str]) -> None:
    statement = _parse_one(sql)
    if not isinstance(statement, exp.Select):
        raise QueryRejected("only SELECT is allowed")
    for table in statement.find_all(exp.Table):
        if table.db or table.name.lower() not in tables:
            raise QueryRejected(f"table not allowed: {table.sql()}")


def _authorizer(tables: set[str]):
    def allow(action, first, second, database, trigger):
        if action == sqlite3.SQLITE_SELECT:
            return sqlite3.SQLITE_OK
        if action == sqlite3.SQLITE_READ and first.lower() in tables:
            return sqlite3.SQLITE_OK
        if action == sqlite3.SQLITE_FUNCTION and second.lower() in FUNCTIONS:
            return sqlite3.SQLITE_OK
        return sqlite3.SQLITE_DENY
    return allow


def run(db_path: Path, sql: str, params: dict | None = None, *, tables: set[str],
        max_rows: int = MAX_ROWS, timeout: float = TIMEOUT_SECONDS) -> list[tuple]:
    """Run one SELECT and return its rows. Values go in as parameters, never as text."""
    tables = {name.lower() for name in tables}
    check(sql, tables)
    address = Path(db_path).resolve().as_uri() + "?mode=ro"
    connection = sqlite3.connect(address, uri=True)
    try:
        connection.set_authorizer(_authorizer(tables))
        deadline = time.monotonic() + timeout
        connection.set_progress_handler(lambda: time.monotonic() > deadline, 1_000)
        rows = connection.execute(sql, params or {}).fetchmany(max_rows + 1)
    except sqlite3.Error as error:
        raise QueryRejected(f"the database refused the query: {error}") from error
    finally:
        connection.close()
    if len(rows) > max_rows:
        raise QueryRejected(f"more than {max_rows} rows")
    return rows
