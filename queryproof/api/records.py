from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal
from uuid import UUID

Role = Literal["viewer", "developer", "admin"]
ROLES: tuple[Role, ...] = ("viewer", "developer", "admin")
Kind = Literal["sql", "question"]
Status = Literal["queued", "running", "done", "failed"]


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


@dataclass(frozen=True)
class User:
    id: UUID
    email: str
    password_hash: str = field(repr=False)
    role: Role
    created_at: datetime


@dataclass(frozen=True)
class Query:
    id: UUID
    user_id: UUID
    kind: Kind
    text: str
    status: Status
    result: dict | None
    error: str | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
