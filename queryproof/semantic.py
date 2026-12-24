"""The saved guide to the database, which the AI reads instead of exploring.

It joins two kinds of file. The YAML files hold meaning, written by a person, and
semantic/profile.json holds measurements, written by a script.

The scope decides how much of the database the AI is told about and may read:

  core   the first five tables
  all    those five and the sixteen government report tables

Asking the same questions in both scopes shows what a bigger database costs.
"""

import hashlib
import json
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from typing import Literal

import yaml

from .config import OWNER, ROOT

Scope = Literal["core", "all"]
# Later files add to earlier ones. A topic with the same name replaces the earlier one.
SCOPES: dict[Scope, tuple[str, ...]] = {
    "core": ("model.yaml",),
    "all": ("model.yaml", "reports.yaml"),
}
PROFILE = ROOT / "semantic" / "profile.json"


def read_schema(cursor) -> dict[str, dict[str, str]]:
    """Read the real tables and columns from Oracle: {table: {column: type}}."""
    cursor.execute(
        """
        select lower(table_name), lower(column_name),
               data_type || case when data_type = 'VARCHAR2' then '(' || data_length || ')' end
        from all_tab_columns where owner = :owner
        order by table_name, column_id
        """,
        owner=OWNER,
    )
    schema: dict[str, dict[str, str]] = {}
    for table, column, data_type in cursor:
        schema.setdefault(table, {})[column] = data_type
    return schema


@dataclass(frozen=True)
class Topic:
    """One piece of the guide, small enough to look up on its own."""

    name: str
    title: str
    text: str
    also_called: tuple[str, ...]
    columns: tuple[str, ...]
    column_facts: str

    def render(self) -> str:
        return f"## {self.title}\n{self.text}\nColumns:\n{self.column_facts}"


def describe_column(name: str, fact: dict) -> str:
    parts = [fact["type"]]
    if "values" in fact:
        parts.append("values: " + ", ".join(map(str, fact["values"])))
    else:
        parts.append(f"{fact['min']} to {fact['max']}")
    if fact["empty_percent"]:
        parts.append(f"{fact['empty_percent']}% empty")
    return f"- {name}: {'; '.join(parts)}"


class Guide:
    def __init__(self, scope: Scope = "all", folder: Path = ROOT / "semantic"):
        self.scope = scope
        self.model = {"overview": "", "tables": {}, "joins": [], "shared": [], "topics": {}}
        for name in SCOPES[scope]:
            part = yaml.safe_load((folder / name).read_text())
            self.model["overview"] = part["overview"]
            self.model["tables"] |= part["tables"]
            self.model["joins"] += part["joins"]
            self.model["shared"] += part["shared"]
            self.model["topics"] |= part["topics"]
        measured = json.loads((folder / PROFILE.name).read_text())
        self.profile = {table: measured[table] for table in self.model["tables"]}

    @property
    def tables(self) -> list[str]:
        """The tables the AI may read in this scope."""
        return list(self.model["tables"])

    @cached_property
    def topics(self) -> list[Topic]:
        topics = []
        for name, entry in self.model["topics"].items():
            facts = []
            for column in entry["columns"]:
                table, field = column.split(".")
                facts.append(describe_column(column, self.profile[table]["columns"][field]))
            topics.append(
                Topic(
                    name,
                    entry["title"],
                    entry["text"],
                    tuple(entry["also_called"]),
                    tuple(entry["columns"]),
                    "\n".join(facts),
                )
            )
        return topics

    @cached_property
    def summary(self) -> str:
        """The short part every question needs: what exists and how it joins."""
        tables = "\n".join(
            f"- {name} ({self.profile[name]['rows']:,} rows): {meaning}\n"
            f"  columns: {', '.join(self.profile[name]['columns'])}"
            for name, meaning in self.model["tables"].items()
        )
        joins = "\n".join(f"- {join}" for join in self.model["joins"])
        return f"{self.model['overview']}\n\nTables:\n{tables}\n\nJoins:\n{joins}"

    @cached_property
    def full_text(self) -> str:
        return "\n\n".join([self.summary, *(topic.render() for topic in self.topics)])

    @cached_property
    def version(self) -> str:
        """Changes whenever the guide does, so a score can be tied to its guide."""
        return hashlib.sha256(self.full_text.encode()).hexdigest()[:12]

    def problems(self, schema: dict[str, dict[str, str]]) -> list[str]:
        """List every way the guide disagrees with the real database.

        A guide that has gone out of date is worse than none, because the AI trusts
        it. The tests call this, so a table change without a guide change fails.
        """
        found = []
        if self.scope == "all" and set(self.tables) != set(schema):
            found.append("the guide and the database list different tables")
        schema = {table: schema[table] for table in self.tables if table in schema}
        measured = {
            table: {column: fact["type"] for column, fact in entry["columns"].items()}
            for table, entry in self.profile.items()
        }
        if measured != schema:
            found.append("semantic/profile.json is out of date: run scripts/profile_database.py")
        real = {f"{table}.{column}" for table, columns in schema.items() for column in columns}
        explained = {column for topic in self.model["topics"].values() for column in topic["columns"]}
        found += [f"the guide explains {c}, which does not exist" for c in sorted(explained - real)]
        shared = set(self.model["shared"])
        unexplained = {c for c in real - explained if not {c, c.split(".")[1]} & shared}
        found += [f"the guide does not explain {c}" for c in sorted(unexplained)]
        return found
