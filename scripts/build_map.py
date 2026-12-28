"""Build the map of the database once and save it in semantic/map.json.

    python scripts/build_map.py

Run this only after the tables change. The map's links are Oracle's foreign keys.
"""

import json
import sys
from pathlib import Path

import oracledb

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from queryproof.config import ORACLE_DSN, OWNER, secret
from queryproof.schema_map import MAP, read_map
from queryproof.semantic import Guide


def main() -> None:
    with (
        oracledb.connect(user=OWNER, password=secret("QP_OWNER_PASSWORD"), dsn=ORACLE_DSN) as db,
        db.cursor() as cursor,
    ):
        built = read_map(cursor, Guide("all"))
    MAP.write_text(json.dumps(built, indent=1) + "\n")
    print(f"Saved {len(built['tables'])} tables and {len(built['links'])} links to {MAP.name}")


if __name__ == "__main__":
    main()
