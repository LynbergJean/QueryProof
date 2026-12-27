"""The database must refuse harm by itself, even if the guard were missing."""

import oracledb
import pytest

from queryproof.config import ORACLE_DSN, OWNER, READER, secret
from queryproof.database import Database, QueryFailed
from queryproof.guard import UnsafeQuery
from queryproof.semantic import Guide

pytestmark = pytest.mark.db


@pytest.fixture(scope="module")
def reader():
    """A plain connection as the AI's account, with no guard in the way."""
    with oracledb.connect(
        user=READER, password=secret("QP_READER_PASSWORD"), dsn=ORACLE_DSN
    ) as connection:
        yield connection.cursor()


@pytest.mark.parametrize(
    "sql",
    [
        f"delete from {OWNER}.flights where rownum = 1",
        f"update {OWNER}.airlines set airline_name = 'x'",
        f"insert into {OWNER}.airlines values ('ZZ', 'x')",
        f"drop table {OWNER}.airlines",
        "create table mine (a number)",
        f"select * from {OWNER}.airlines for update",
        "select * from sys.user$",
    ],
)
def test_account_cannot_do_harm(reader, sql):
    with pytest.raises(oracledb.DatabaseError):
        reader.execute(sql)
        reader.fetchall()


@pytest.fixture(scope="module")
def database():
    database = Database(Guide("core").tables)
    yield database
    database.close()


def test_long_results_are_cut(database):
    result = database.run("select flight_id from flights", max_rows=10)
    assert len(result.rows) == 10 and result.truncated


def test_guard_is_always_applied(database):
    with pytest.raises(UnsafeQuery):
        database.run("drop table flights")


def test_scope_limits_what_can_be_read(database):
    with pytest.raises(UnsafeQuery, match="There is no table"):
        database.run("select count(*) from ticket_fares")


def test_errors_explain_what_went_wrong(database):
    with pytest.raises(QueryFailed, match="ORA-00904"):
        database.run("select no_such_column from flights")


def test_slow_queries_are_stopped(database):
    connection = database._pool.acquire()
    connection.call_timeout = 500
    database._pool.release(connection)
    with pytest.raises(QueryFailed, match="DPY-4024|DPI-1067|ORA-"):
        database.run("select count(*) from flights a join flights b on a.distance < b.distance")


def test_limited_reads_only_the_given_tables(database):
    limited = database.limited_to(["FLIGHTS"])
    assert limited.run("select count(*) from flights where rownum <= 1").rows
    with pytest.raises(UnsafeQuery, match="Access denied: this account can't read AIRLINES"):
        limited.run("select count(*) from airlines")
    assert database.run("select count(*) from airlines").rows


def test_limiting_cannot_add_a_table(database):
    limited = database.limited_to(["flights", "ticket_fares"])
    assert limited.tables == ["flights"]
    with pytest.raises(UnsafeQuery, match="There is no table"):
        limited.run("select count(*) from ticket_fares")


def test_no_tables_reads_nothing(database):
    limited = database.limited_to([])
    with pytest.raises(UnsafeQuery):
        limited.run("select count(*) from flights")
