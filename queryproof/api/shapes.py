from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field, StringConstraints

from .records import Kind, Role, Status


class ColumnOut(BaseModel):
    name: str
    type: str
    empty_percent: float


class TableSummary(BaseModel):
    name: str
    meaning: str
    rows: int
    column_count: int


class TableDetail(BaseModel):
    name: str
    meaning: str
    rows: int
    columns: list[ColumnOut]
    joins: list[str]


class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=12, max_length=128)


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(max_length=128)


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"


class RoleIn(BaseModel):
    role: Role


class UserOut(BaseModel):
    id: UUID
    email: str
    role: Role
    created_at: datetime


Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class SqlIn(BaseModel):
    sql: Text = Field(max_length=10_000)


class QuestionIn(BaseModel):
    question: Text = Field(max_length=500)


class QuerySummary(BaseModel):
    id: UUID
    kind: Kind
    text: str
    status: Status
    created_at: datetime


class QueryDetail(QuerySummary):
    result: dict | None
    error: str | None
    started_at: datetime | None
    finished_at: datetime | None
