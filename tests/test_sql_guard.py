"""Lineage filters are untrusted text. These tests are the attacks the guard must stop."""
import sqlite3

import pytest

from ips.sql_guard import QueryRejected, condition, run

TABLES = {"t"}


@pytest.fixture
def db(tmp_path):
    path = tmp_path / "test.db"
    connection = sqlite3.connect(path)
    connection.executescript("""
        CREATE TABLE t (id INTEGER PRIMARY KEY, who INTEGER, day TEXT, note TEXT);
        CREATE TABLE secrets (x TEXT);
        INSERT INTO t VALUES (1, 10, '2026-12-01', 'alpha'), (2, 10, '2026-12-02', 'beta'),
                             (3, 11, '2026-12-03', 'gamma');
        INSERT INTO secrets VALUES ('hidden');
    """)
    connection.commit()
    connection.close()
    return path


def test_plain_select_with_bound_values(db):
    rows = run(db, "SELECT id FROM t WHERE day >= :start ORDER BY id",
               {"start": "2026-12-02"}, tables=TABLES)
    assert rows == [(2,), (3,)]


def test_condition_is_rewritten_without_comments():
    text = condition("note = 'alpha' /* sneaky */")
    assert "sneaky" not in text and "note" in text


@pytest.mark.parametrize("text", [
    "1=1; DROP TABLE t",
    "1=1) --",
    "1=1) OR (1=1",
    "1) UNION SELECT (x",
    "1) GROUP BY (1",
    "",
])
def test_filter_cannot_break_out_of_its_place(text):
    with pytest.raises(QueryRejected):
        condition(text)


@pytest.mark.parametrize("sql", [
    "DROP TABLE t",
    "DELETE FROM t",
    "UPDATE t SET note = 'x'",
    "SELECT * FROM secrets",
    "SELECT * FROM sqlite_master",
    "SELECT * FROM t WHERE note IN (SELECT x FROM secrets)",
    "SELECT * FROM t UNION SELECT x, x, x, x FROM secrets",
    "SELECT * FROM t; SELECT * FROM t",
    "ATTACH DATABASE 'other.db' AS other",
    "PRAGMA table_info(t)",
    "SELECT * FROM pragma_table_info('secrets')",
    "SELECT load_extension('evil') FROM t",
    "SELECT randomblob(1000000000) FROM t",
])
def test_unsafe_queries_are_rejected(db, sql):
    before = db.read_bytes()
    with pytest.raises(QueryRejected):
        run(db, sql, tables=TABLES)
    assert db.read_bytes() == before


def test_row_limit(db):
    with pytest.raises(QueryRejected, match="rows"):
        run(db, "SELECT * FROM t", tables=TABLES, max_rows=2)


def test_time_limit(db):
    joins = ", ".join(f"t AS t{i}" for i in range(20))  # 3 to the power 20 rows
    with pytest.raises(QueryRejected, match="interrupted"):
        run(db, f"SELECT count(*) FROM {joins}", tables=TABLES, timeout=0.05)


def test_unknown_column_is_rejected(db):
    with pytest.raises(QueryRejected):
        run(db, "SELECT nothing FROM t", tables=TABLES)
