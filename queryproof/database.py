"""Run checked queries as the read-only user, with limits on time and size."""

import copy
import time
from collections.abc import Collection
from dataclasses import dataclass

import oracledb

from .config import ORACLE_DSN, OWNER, READER, secret
from .guard import CheckedQuery, NotAllowed, UnsafeQuery, check

MAX_ROWS = 200
TIMEOUT_SECONDS = 30


class AccessDenied(UnsafeQuery):
    pass


class QueryFailed(RuntimeError):
    """Oracle refused or stopped the query. The message is safe to show the model."""


def problem(error: Exception) -> str:
    """Why a query did not run, in one word a person can act on.

    permission   it reads a table this account was not given
    not_allowed  it does more than one plain read
    bad_query    it is not valid, names something that doesn't exist, or Oracle refused it
    """
    if isinstance(error, AccessDenied):
        return "permission"
    if isinstance(error, NotAllowed):
        return "not_allowed"
    return "bad_query"


@dataclass(frozen=True)
class Result:
    columns: list[str]
    rows: list[tuple]
    truncated: bool
    seconds: float

    def __post_init__(self):
        object.__setattr__(self, "rows", [tuple(row) for row in self.rows])


class Database:
    """A small pool of read-only connections that can see only the given tables."""

    def __init__(self, tables: Collection[str], size: int = 2):
        self.tables = tables
        self.hidden: list[str] = []
        self._pool = oracledb.create_pool(
            user=READER,
            password=secret("QP_READER_PASSWORD"),
            dsn=ORACLE_DSN,
            min=1,
            max=size,
            getmode=oracledb.POOL_GETMODE_WAIT,
            session_callback=self._prepare,
        )

    @staticmethod
    def _prepare(connection: oracledb.Connection, _tag) -> None:
        connection.call_timeout = TIMEOUT_SECONDS * 1000
        connection.current_schema = OWNER

    def run(self, sql: str, max_rows: int = MAX_ROWS) -> Result:
        """Check and run one query. Raises UnsafeQuery or QueryFailed."""
        checked = self.check_query(sql)
        started = time.perf_counter()
        try:
            with self._pool.acquire() as connection, connection.cursor() as cursor:
                cursor.arraysize = max_rows + 1
                cursor.execute(checked.sql)
                rows = cursor.fetchmany(max_rows + 1)
                columns = [column.name for column in cursor.description]
        except oracledb.Error as error:
            raise QueryFailed(str(error).splitlines()[0]) from error
        return Result(
            columns, rows[:max_rows], len(rows) > max_rows, time.perf_counter() - started
        )

    def check_query(self, sql: str) -> CheckedQuery:
        try:
            return check(sql, self.tables)
        except UnsafeQuery as refused:
            if not self.hidden:
                raise
            try:
                wider = check(sql, [*self.tables, *self.hidden])
            except UnsafeQuery:
                raise refused from None
            denied = sorted(wider.tables - {table.upper() for table in self.tables})
            if not denied:
                raise refused
            readable = ", ".join(sorted(table.upper() for table in self.tables)) or "no tables"
            raise AccessDenied(
                f"Access denied: this account can't read {', '.join(denied)}. "
                f"It can read {readable}."
            ) from None

    def limited_to(self, tables: Collection[str]) -> "Database":
        allowed = {table.upper() for table in tables}
        limited = copy.copy(self)
        limited.tables = [table for table in self.tables if table.upper() in allowed]
        limited.hidden = [*self.hidden, *(t for t in self.tables if t.upper() not in allowed)]
        return limited

    def close(self) -> None:
        self._pool.close(force=True)
