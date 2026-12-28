"""The map of the database: its tables, their columns and the links between them.

The links come only from the foreign keys Oracle enforces, so the map can't show a
relationship the database doesn't have. scripts/build_map.py builds it once and saves
it in semantic/map.json. tests/test_schema_map.py checks the saved map still matches
Oracle, so it can't drift.
"""

import json

from .config import OWNER, ROOT
from .semantic import Guide

MAP = ROOT / "semantic" / "map.json"


def _rows(cursor, sql: str) -> list[tuple]:
    cursor.execute(sql, owner=OWNER)
    return cursor.fetchall()


def read_map(cursor, guide: Guide) -> dict:
    """Build the map from Oracle's catalog, for the tables in the guide."""
    wanted = set(guide.tables)
    columns: dict[str, list[dict]] = {}
    for table, column, data_type, nullable in _rows(
        cursor,
        """
        select lower(table_name), lower(column_name),
               data_type || case when data_type = 'VARCHAR2' then '(' || data_length || ')' end,
               nullable
        from all_tab_columns where owner = :owner
        order by table_name, column_id
        """,
    ):
        columns.setdefault(table, []).append(
            {"name": column, "type": data_type, "nullable": nullable == "Y"}
        )
    keys: dict[str, list[str]] = {}
    for table, column in _rows(
        cursor,
        """
        select lower(c.table_name), lower(cc.column_name)
        from all_constraints c
        join all_cons_columns cc on cc.owner = c.owner and cc.constraint_name = c.constraint_name
        where c.owner = :owner and c.constraint_type = 'P'
        order by c.table_name, cc.position
        """,
    ):
        keys.setdefault(table, []).append(column)
    links: dict[str, dict] = {}
    for name, table, column, target, target_column in _rows(
        cursor,
        """
        select lower(a.constraint_name), lower(a.table_name), lower(ac.column_name),
               lower(r.table_name), lower(rc.column_name)
        from all_constraints a
        join all_cons_columns ac on ac.owner = a.owner and ac.constraint_name = a.constraint_name
        join all_constraints r on r.owner = a.r_owner and r.constraint_name = a.r_constraint_name
        join all_cons_columns rc
          on rc.owner = r.owner and rc.constraint_name = r.constraint_name
         and rc.position = ac.position
        where a.owner = :owner and a.constraint_type = 'R'
        order by a.table_name, a.constraint_name, ac.position
        """,
    ):
        if table in wanted and target in wanted:
            link = links.setdefault(
                name, {"name": name, "from": table, "columns": [], "to": target, "to_columns": []}
            )
            link["columns"].append(column)
            link["to_columns"].append(target_column)
    return {
        "tables": [
            {
                "name": table,
                "meaning": guide.model["tables"][table],
                "rows": guide.profile[table]["rows"],
                "primary_key": keys.get(table, []),
                "columns": columns.get(table, []),
            }
            for table in sorted(wanted)
        ],
        "links": sorted(links.values(), key=lambda link: (link["from"], link["name"])),
    }


def load() -> dict:
    return json.loads(MAP.read_text())


def for_tables(full: dict, tables: list[str]) -> dict:
    """The part of the map one user may see: their tables, and links between them."""
    allowed = {table.lower() for table in tables}
    return {
        "tables": [table for table in full["tables"] if table["name"] in allowed],
        "links": [
            link for link in full["links"] if link["from"] in allowed and link["to"] in allowed
        ],
    }
