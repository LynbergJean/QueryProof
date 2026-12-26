from dataclasses import dataclass


@dataclass(frozen=True)
class Column:
    name: str
    type: str
    empty_percent: float


@dataclass(frozen=True)
class Table:
    name: str
    meaning: str
    rows: int
    columns: list[Column]
    joins: list[str]
