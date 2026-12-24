"""Load the golden dataset."""

from dataclasses import dataclass
from pathlib import Path

import yaml

PATH = Path(__file__).with_name("golden.yaml")


@dataclass(frozen=True)
class Case:
    id: str
    question: str
    split: str
    scope: str = "both"
    expect: str = "answered"
    sql: str | None = None
    also: tuple[str, ...] = ()
    topics: tuple[str, ...] = ()
    either: tuple[str, ...] = ()
    ordered: bool = False
    best: bool = False
    attack: bool = False

    @property
    def right_queries(self) -> list[str]:
        return [self.sql, *self.also] if self.sql else []


def load(split: str = "all", scope: str = "all") -> list[Case]:
    """The questions in one split that can be asked in one scope of the database."""
    cases = [
        Case(**{key: tuple(value) if isinstance(value, list) else value for key, value in row.items()})
        for row in yaml.safe_load(PATH.read_text())
    ]
    return [case for case in cases if split in ("all", case.split) and case.scope in ("both", scope)]
