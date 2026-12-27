"""Run checked queries as the read-only user, with limits on time and size."""

import copy
import time
from collections.abc import Collection
from dataclasses import dataclass

import oracledb

from .config import ORACLE_DSN, OWNER, READER, secret
from .guard import check

MAX_ROWS = 200
TIMEOUT_SECONDS = 30


class QueryFailed(RuntimeError):
    """Oracle refused or stopped the query. The message is safe to show the model."""


@dataclass(frozen=True)
class Result:
    columns: list[str]
    rows: list[tuple]
    truncated: bool
    seconds: float


class Database:
    """A small pool of read-only connections that can see only the given tables."""

    def __init__(self, tables: Collection[str], size: int = 2):
        self.tables = tables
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
        checked = check(sql, self.tables)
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

    def limited_to(self, tables: Collection[str]) -> "Database":
        allowed = {table.upper() for table in tables}
        limited = copy.copy(self)
        limited.tables = [table for table in self.tables if table.upper() in allowed]
        return limited

    def close(self) -> None:
        self._pool.close(force=True)
