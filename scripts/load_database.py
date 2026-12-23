"""Create the QueryProof schema in Oracle and load every table.

    python scripts/load_database.py                 # all downloaded months
    python scripts/load_database.py --months 7      # one month, for a quick try

This drops and rebuilds everything, so it always ends in the same state. It
creates two accounts:

  QUERYPROOF         owns the tables; used only by the scripts in this folder
  QUERYPROOF_READER  the only account the AI uses; it can read and nothing else
"""

import argparse
import csv
import io
import sys
import time
import zipfile
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime
from pathlib import Path

import oracledb

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from build_seeds import clean_tail  # noqa: E402
from download_flights import parse_months  # noqa: E402
from queryproof.config import ORACLE_DSN, OWNER, READER, secret  # noqa: E402

TABLES = ["airlines", "airports", "aircraft", "airport_weather", "flights"]
BATCH = 50_000


def text(value: str) -> str | None:
    return value or None


def whole(value: str) -> int | None:
    # The source writes whole numbers as "12.00".
    return int(float(value)) if value else None


def date(value: str) -> datetime:
    return datetime.strptime(value, "%Y-%m-%d")


def number(value: str) -> float | None:
    return float(value) if value else None


# Our column name, the name in the source file, and how to convert it.
FLIGHT_COLUMNS = [
    ("flight_date", "FlightDate", date),
    ("carrier_code", "Reporting_Airline", text),
    ("flight_number", "Flight_Number_Reporting_Airline", whole),
    ("tail_number", "Tail_Number", lambda value: clean_tail(value) or None),
    ("origin", "Origin", text),
    ("dest", "Dest", text),
    ("crs_dep_time", "CRSDepTime", whole),
    ("dep_time", "DepTime", whole),
    ("dep_delay", "DepDelay", whole),
    ("taxi_out", "TaxiOut", whole),
    ("taxi_in", "TaxiIn", whole),
    ("crs_arr_time", "CRSArrTime", whole),
    ("arr_time", "ArrTime", whole),
    ("arr_delay", "ArrDelay", whole),
    ("cancelled", "Cancelled", whole),
    ("cancellation_code", "CancellationCode", text),
    ("diverted", "Diverted", whole),
    ("crs_elapsed_time", "CRSElapsedTime", whole),
    ("actual_elapsed_time", "ActualElapsedTime", whole),
    ("air_time", "AirTime", whole),
    ("distance", "Distance", whole),
    ("carrier_delay", "CarrierDelay", whole),
    ("weather_delay", "WeatherDelay", whole),
    ("nas_delay", "NASDelay", whole),
    ("security_delay", "SecurityDelay", whole),
    ("late_aircraft_delay", "LateAircraftDelay", whole),
]

SEED_TYPES = {
    "airport_weather": [text, date, text, number, number, number, number, number, number],
    "airports": [text, text, text, text, text, number, number, number],
    "aircraft": [text, text, text, whole, whole, whole, whole],
    "airlines": [text, text],
}


def run_script(cursor: oracledb.Cursor, path: Path) -> None:
    lines = [line for line in path.read_text().splitlines() if not line.startswith("--")]
    for statement in "\n".join(lines).split(";"):
        if statement.strip():
            cursor.execute(statement)


def create_accounts() -> None:
    with (
        oracledb.connect(
            user="system", password=secret("ORACLE_SYSTEM_PASSWORD"), dsn=ORACLE_DSN
        ) as connection,
        connection.cursor() as cursor,
    ):
        for user in (READER, OWNER):
            cursor.execute(f"drop user if exists {user} cascade")
        cursor.execute(
            f'create user {OWNER} identified by "{secret("QP_OWNER_PASSWORD")}" '
            "default tablespace users quota unlimited on users"
        )
        cursor.execute(f"grant create session, create table, create sequence to {OWNER}")
        # READ ONLY makes Oracle itself refuse any change from this account,
        # whatever privileges it might be given later by mistake.
        cursor.execute(
            f'create user {READER} identified by "{secret("QP_READER_PASSWORD")}" read only'
        )
        cursor.execute(f"grant create session to {READER}")


def load_seed(connection: oracledb.Connection, table: str) -> None:
    with (ROOT / "data" / "seed" / f"{table}.csv").open(newline="") as file:
        reader = csv.reader(file)
        header = next(reader)
        types = SEED_TYPES[table]
        rows = [tuple(to(value) for to, value in zip(types, row, strict=True)) for row in reader]
    connection.direct_path_load(OWNER, table.upper(), header, rows)
    print(f"  {table}: {len(rows):,} rows")


def load_month(path: Path) -> int:
    """Load one monthly file. Each month runs in its own process."""
    total, rows = 0, []
    names = [name for name, _, _ in FLIGHT_COLUMNS]
    with (
        oracledb.connect(
            user=OWNER, password=secret("QP_OWNER_PASSWORD"), dsn=ORACLE_DSN
        ) as connection,
        zipfile.ZipFile(path) as archive,
        connection.cursor() as cursor,
    ):
        insert = (
            f"insert into flights ({', '.join(names)}) "
            f"values ({', '.join(f':{i + 1}' for i in range(len(names)))})"
        )
        member = next(n for n in archive.namelist() if n.endswith(".csv"))
        with archive.open(member) as raw:
            reader = csv.reader(io.TextIOWrapper(raw, "utf-8"))
            header = next(reader)
            columns = [(header.index(source), to) for _, source, to in FLIGHT_COLUMNS]
            for row in reader:
                rows.append(tuple([to(row[i]) for i, to in columns]))
                if len(rows) == BATCH:
                    cursor.executemany(insert, rows)
                    total += len(rows)
                    rows = []
        if rows:
            cursor.executemany(insert, rows)
            total += len(rows)
        connection.commit()
    return total


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--year", type=int, default=2025)
    parser.add_argument("--months", type=parse_months, default="1-12")
    args = parser.parse_args()
    paths = [
        ROOT / "data" / "raw" / f"flights_{args.year}_{month:02d}.zip" for month in args.months
    ]
    missing = [path.name for path in paths if not path.exists()]
    if missing:
        raise SystemExit(f"Missing {', '.join(missing)}. Run scripts/download_flights.py first.")

    started = time.time()
    print("Creating accounts and tables")
    create_accounts()
    with (
        oracledb.connect(
            user=OWNER, password=secret("QP_OWNER_PASSWORD"), dsn=ORACLE_DSN
        ) as connection,
        connection.cursor() as cursor,
    ):
        run_script(cursor, ROOT / "db" / "schema.sql")
        for table in TABLES[:-1]:
            load_seed(connection, table)
        # Two at a time, because Oracle Free uses at most two processor cores.
        with ProcessPoolExecutor(2) as pool:
            for path, count in zip(paths, pool.map(load_month, paths), strict=True):
                print(f"  {path.name}: {count:,} flights")
        print("Building indexes and statistics")
        run_script(cursor, ROOT / "db" / "indexes.sql")
        # Oracle uses these statistics to choose a fast way to run each query.
        cursor.callproc("dbms_stats.gather_schema_stats", [OWNER])
        for table in TABLES:
            # READ, unlike SELECT, does not allow locking rows.
            cursor.execute(f"grant read on {table} to {READER}")
        cursor.execute("select round(sum(bytes) / power(1024, 3), 2) from user_segments")
        size = cursor.fetchone()[0]
    print(f"Done in {time.time() - started:.0f} seconds. Database size: {size} GB of the 12 GB limit.")


if __name__ == "__main__":
    main()
