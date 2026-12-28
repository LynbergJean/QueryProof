from typing import Any, Literal

from pydantic import BaseModel, Field

MAX_QUESTION_LENGTH = 500


class QueryRequest(BaseModel):
    question: str = Field(min_length=1, max_length=MAX_QUESTION_LENGTH)


class QueryTable(BaseModel):
    columns: list[str]
    rows: list[list[Any]]
    truncated: bool


class QueryAnswer(BaseModel):
    status: Literal["answered", "needs_clarification", "cannot_answer", "failed", "blocked"]
    answer: str
    sql: str | None
    table: QueryTable | None
    seconds: float
