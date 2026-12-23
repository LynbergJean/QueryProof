"""The saved guide to the database, which the AI reads instead of exploring.

It joins two files: semantic/model.yaml holds meaning, written by a person, and
semantic/profile.json holds measurements, written by a script.
"""

import hashlib
import json
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

import yaml

from .config import OWNER, ROOT

MODEL = ROOT / "semantic" / "model.yaml"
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
    def __init__(self, model: Path = MODEL, profile: Path = PROFILE):
        self.model = yaml.safe_load(model.read_text())
        self.profile = json.loads(profile.read_text())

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
        measured = {
            table: {column: fact["type"] for column, fact in entry["columns"].items()}
            for table, entry in self.profile.items()
        }
        if measured != schema:
            found.append("semantic/profile.json is out of date: run scripts/profile_database.py")
        if set(self.model["tables"]) != set(schema):
            found.append("model.yaml and the database list different tables")
        real = {f"{table}.{column}" for table, columns in schema.items() for column in columns}
        explained = {column for topic in self.model["topics"].values() for column in topic["columns"]}
        found += [f"model.yaml explains {c}, which does not exist" for c in sorted(explained - real)]
        # The two ends of a join are covered by the joins list.
        unexplained = real - explained - {"flights.origin", "flights.dest", "airlines.carrier_code"}
        found += [f"model.yaml does not explain {c}" for c in sorted(unexplained)]
        return found
