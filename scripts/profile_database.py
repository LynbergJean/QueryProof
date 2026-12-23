"""Measure every column and save the facts in semantic/profile.json.

    python scripts/profile_database.py

Run this after the tables change. The AI then knows each column's type, range,
gaps and common values without spending a query to find out.
"""

import json
import sys
from datetime import datetime
from decimal import Decimal
from pathlib import Path

import oracledb

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from queryproof.config import ORACLE_DSN, OWNER, secret  # noqa: E402
from queryproof.semantic import PROFILE, read_schema  # noqa: E402

# Columns with this many different values or fewer have them all listed.
LIST_UP_TO = 20


def plain(value):
    if isinstance(value, datetime):
        return value.date().isoformat()
    return float(value) if isinstance(value, Decimal) else value


def profile_table(cursor: oracledb.Cursor, table: str, columns: dict[str, str]) -> dict:
    # One pass over the table measures every column at once.
    measures = ", ".join(
        f"count({c}), count(distinct {c}), min({c}), max({c})" for c in columns
    )
    cursor.execute(f"select count(*), {measures} from {table}")
    total, *numbers = cursor.fetchone()
    facts = {}
    for position, (column, data_type) in enumerate(columns.items()):
        filled, distinct, low, high = numbers[position * 4 : position * 4 + 4]
        fact = {
            "type": data_type,
            "empty_percent": round(100 * (total - filled) / total, 2),
            "distinct": distinct,
        }
        if distinct <= LIST_UP_TO:
            cursor.execute(
                f"select distinct {column} from {table} where {column} is not null order by 1"
            )
            fact["values"] = [plain(value) for (value,) in cursor]
        else:
            fact["min"], fact["max"] = plain(low), plain(high)
        facts[column] = fact
    return {"rows": total, "columns": facts}


def main() -> None:
    with (
        oracledb.connect(
            user=OWNER, password=secret("QP_OWNER_PASSWORD"), dsn=ORACLE_DSN
        ) as connection,
        connection.cursor() as cursor,
    ):
        schema = read_schema(cursor)
        profile = {}
        for table, columns in schema.items():
            print(f"Measuring {table}")
            profile[table] = profile_table(cursor, table, columns)
    PROFILE.write_text(json.dumps(profile, indent=1) + "\n")
    print(f"Saved {PROFILE.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
