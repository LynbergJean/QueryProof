"""Check a query before it reaches the database.

The model's SQL is treated as untrusted input. It is parsed into a syntax tree
and allowed only if every part is on a list of things we expect. An allow-list
fails safe: something nobody thought of is refused. A block-list would let it in.

This is the second lock, not the only one. The database account is read-only, so
a query that somehow got past this check still could not change anything.
"""

from collections.abc import Collection
from dataclasses import dataclass

import sqlglot
from sqlglot import exp

# Every function a query may call. sqlglot turns the functions it knows into classes.
FUNCTIONS = (
    # Numbers
    exp.Abs, exp.Acos, exp.Asin, exp.Atan2, exp.Ceil, exp.Cos, exp.Exp, exp.Floor,
    exp.Greatest, exp.Least, exp.Ln, exp.Log, exp.Nanvl, exp.Pow, exp.Round, exp.Sign,
    exp.Sin, exp.Sqrt, exp.Tan, exp.Trunc, exp.WidthBucket,
    # Totals and averages
    exp.AnyValue, exp.ApproxDistinct, exp.Avg, exp.Corr, exp.Count, exp.CovarPop,
    exp.CovarSamp, exp.GroupConcat, exp.Grouping, exp.GroupingId, exp.Max, exp.Median,
    exp.Min, exp.PercentileCont, exp.PercentileDisc, exp.RegrSlope, exp.Stddev,
    exp.StddevPop, exp.StddevSamp, exp.Sum, exp.Variance, exp.VariancePop,
    # Ranking and comparing rows
    exp.CumeDist, exp.DenseRank, exp.FirstValue, exp.Lag, exp.LastValue, exp.Lead,
    exp.NthValue, exp.Ntile, exp.PercentRank, exp.Rank, exp.RowNumber,
    # Logic and conversion
    exp.And, exp.Case, exp.Cast, exp.Coalesce, exp.DecodeCase, exp.Exists, exp.If,
    exp.Nullif, exp.Nvl2, exp.Or, exp.ToChar, exp.ToNumber, exp.Xor,
    # Dates
    exp.AddMonths, exp.CurrentDate, exp.CurrentTimestamp, exp.DateStrToDate,
    exp.DateTrunc, exp.Extract, exp.LastDay, exp.MonthsBetween, exp.NextDay,
    exp.StrToDate, exp.StrToTime, exp.Systimestamp,
    # Text
    exp.Concat, exp.Initcap, exp.Length, exp.Lower, exp.Pad, exp.RegexpCount,
    exp.RegexpInstr, exp.RegexpLike, exp.RegexpReplace, exp.RegexpSubstr, exp.Replace,
    exp.StrPosition, exp.Substring, exp.Translate, exp.Trim, exp.Upper,
)
# Functions it does not know stay as plain names, so they are listed separately.
FUNCTION_NAMES = {
    "BITAND", "NUMTODSINTERVAL", "NUMTOYMINTERVAL", "RATIO_TO_REPORT", "REMAINDER",
    "STATS_MODE", "TO_DSINTERVAL", "TRUNC",
}

FORBIDDEN = (
    exp.Insert, exp.Update, exp.Delete, exp.Merge, exp.Create, exp.Drop, exp.Alter,
    exp.Command, exp.Into, exp.Lock,
)


class UnsafeQuery(ValueError):
    """The query was refused. The message says why, so the model can fix it."""


@dataclass(frozen=True)
class CheckedQuery:
    sql: str
    tables: frozenset[str]


def check(sql: str, tables: Collection[str]) -> CheckedQuery:
    """Return the query if it is one safe read of these tables, or raise UnsafeQuery."""
    allowed_tables = {table.upper() for table in tables}
    sql = sql.strip().rstrip(";").strip()
    try:
        statements = sqlglot.parse(sql, dialect="oracle")
    except sqlglot.errors.SqlglotError as error:
        raise UnsafeQuery(f"This is not valid Oracle SQL: {str(error).splitlines()[0]}") from error
    if len(statements) != 1 or statements[0] is None:
        raise UnsafeQuery("Send exactly one statement.")
    tree = statements[0]
    if not isinstance(tree, exp.Query):
        raise UnsafeQuery("Only SELECT queries are allowed.")

    aliases = allowed_tables | {
        node.alias.upper()
        for node in tree.find_all(exp.Table, exp.Subquery, exp.CTE, exp.Pivot, exp.Lateral)
        if node.alias
    }
    for node in tree.walk():
        if isinstance(node, FORBIDDEN):
            raise UnsafeQuery("Only reading is allowed. Remove anything that writes or locks.")
        if isinstance(node, exp.Dot):
            # package.function(), such as DBMS_LOCK.SLEEP()
            raise UnsafeQuery("Calling database packages is not allowed.")
        if isinstance(node, exp.Column):
            # Some package calls need no brackets, so they look like table.column.
            if node.table and (node.table.upper() not in aliases or node.args.get("db")):
                raise UnsafeQuery(f"{node.sql()} does not belong to a table in the query.")
        if isinstance(node, (exp.Anonymous, exp.AnonymousAggFunc)):
            allowed = str(node.this).upper() in FUNCTION_NAMES
        else:
            allowed = not isinstance(node, exp.Func) or isinstance(node, FUNCTIONS)
        if not allowed:
            raise UnsafeQuery(f"This function is not allowed: {node.sql('oracle')[:60]}")

    used = _real_tables(tree, allowed_tables)
    if not used:
        raise UnsafeQuery("The query must read at least one of the project's tables.")
    return CheckedQuery(sql, frozenset(used))


def _real_tables(tree: exp.Query, allowed: set[str]) -> set[str]:
    """List the database tables the query reads, or raise if one is off limits.

    A name defined in a WITH clause is not a real table, but only after the point
    where it is defined. So the parts are checked in order: otherwise a query could
    read ALL_USERS by defining its own ALL_USERS somewhere else.
    """
    used: set[str] = set()
    defined: set[str] = set()
    top_with = tree.args.get("with_")
    if any(other is not top_with for other in tree.find_all(exp.With)):
        raise UnsafeQuery("Put every WITH clause at the start of the query.")

    def inspect(part: exp.Expression, skip: exp.Expression | None = None) -> None:
        for table in part.find_all(exp.Table):
            if skip is not None and table.find_ancestor(exp.With) is skip:
                continue
            name = table.name.upper()
            if table.args.get("db") or table.args.get("catalog"):
                raise UnsafeQuery("Use plain table names, without a schema or database link.")
            if name in defined or name == "DUAL":
                continue
            if name not in allowed:
                raise UnsafeQuery(
                    f"There is no table {table.name or '(function)'}. "
                    f"The tables are {', '.join(sorted(allowed))}."
                )
            used.add(name)

    for cte in top_with.expressions if top_with else []:
        # Oracle lets a WITH query read itself only if it lists its columns.
        if cte.args["alias"].columns:
            defined.add(cte.alias.upper())
        inspect(cte.this)
        defined.add(cte.alias.upper())
    inspect(tree, skip=top_with)
    return used
