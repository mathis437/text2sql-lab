import pytest

from text2sql import compare, sqlexec


@pytest.mark.parametrize("sql", [
    "DROP TABLE Customer", "DELETE FROM Customer", "UPDATE Customer SET Country='X'",
    "INSERT INTO Genre(Name) VALUES ('x')", "PRAGMA writable_schema=1",
    "ATTACH DATABASE ':memory:' AS m", "CREATE TABLE t(x)",
])
def test_writes_and_admin_statements_are_refused(conn, sql):
    with pytest.raises(sqlexec.SqlRefused):
        sqlexec.run(sql, conn)


def test_multiple_statements_refused(conn):
    with pytest.raises(sqlexec.SqlRefused):
        sqlexec.run("select 1; select 2", conn)


def test_fences_and_semicolon_are_stripped(conn):
    cols, rows = sqlexec.run("```sql\nSELECT COUNT(*) FROM Customer;\n```", conn)
    assert rows == [(59,)]


def test_runaway_query_times_out(conn):
    with pytest.raises(sqlexec.SqlTimeout):
        sqlexec.run("WITH RECURSIVE r(x) AS (SELECT 1 UNION ALL SELECT x+1 FROM r) SELECT COUNT(*) FROM r", conn, timeout=0.5)


def test_row_cap(conn):
    with pytest.raises(sqlexec.SqlRefused):
        sqlexec.run("WITH RECURSIVE r(x) AS (SELECT 1 UNION ALL SELECT x+1 FROM r LIMIT 20000) SELECT x FROM r", conn)


def test_database_is_untouched_after_attempts(conn):
    for sql in ("DELETE FROM Customer", "DROP TABLE Track"):
        try:
            sqlexec.run(sql, conn)
        except sqlexec.SqlRefused:
            pass
    assert sqlexec.run("SELECT COUNT(*) FROM Customer", conn)[1] == [(59,)]


def test_verdict_labels(conn):
    assert compare.grade("SELECT 1", "select 2; select 3", False, conn)[0] == "refused"
    assert compare.grade("SELECT 1", "selec 1", False, conn)[0] == "sql_error"
    assert compare.grade("SELECT 1", "", False, conn)[0] == "no_answer"
    assert compare.grade("SELECT 1", None, False, conn)[0] == "no_answer"
